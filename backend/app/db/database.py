
import sqlite3
from pathlib import Path
from contextlib import contextmanager
from typing import Iterator

from app.config.settings import get_settings


SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS searches (
    id                  TEXT PRIMARY KEY,
    customer_id         TEXT REFERENCES customers(id) ON DELETE CASCADE,
    industry            TEXT NOT NULL,
    requested_location  TEXT NOT NULL,
    actual_data_location TEXT NOT NULL,
    location_resolution TEXT NOT NULL DEFAULT '',
    service_offered     TEXT NOT NULL,
    ideal_customer      TEXT NOT NULL,
    data_mode           TEXT NOT NULL CHECK (data_mode IN ('LIVE', 'SIMULATED')),
    source_attribution  TEXT NOT NULL,
    fallback_reason     TEXT,
    fallback_notice     TEXT,
    total_leads         INTEGER NOT NULL DEFAULT 0,
    status              TEXT NOT NULL CHECK (status IN ('PENDING', 'RUNNING', 'COMPLETED', 'FAILED')),
    created_at          TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS leads (
    id                  TEXT PRIMARY KEY,
    search_id           TEXT NOT NULL REFERENCES searches(id) ON DELETE CASCADE,
    name                TEXT NOT NULL,
    industry            TEXT NOT NULL,
    location            TEXT NOT NULL,
    address             TEXT NOT NULL DEFAULT 'Not available',
    website             TEXT NOT NULL DEFAULT 'Not available',
    phone               TEXT NOT NULL DEFAULT 'Not available',
    email               TEXT NOT NULL DEFAULT 'Not available',
    source_name         TEXT NOT NULL,
    source_url          TEXT NOT NULL DEFAULT 'Not available',
    data_mode           TEXT NOT NULL CHECK (data_mode IN ('LIVE', 'SIMULATED')),
    observed_size       TEXT NOT NULL DEFAULT 'Unverified',
    raw_tags_json       TEXT NOT NULL DEFAULT '{}',
    score_total         INTEGER NOT NULL DEFAULT 0,
    score_tier          TEXT NOT NULL CHECK (score_tier IN ('High', 'Medium', 'Low')),
    score_receipt_json  TEXT NOT NULL DEFAULT '[]',
    analysis_source     TEXT NOT NULL DEFAULT 'not_run'
                        CHECK (analysis_source IN ('gemini', 'template', 'not_run')),
    analysis_summary    TEXT NOT NULL DEFAULT 'Not available',
    opportunities_json  TEXT NOT NULL DEFAULT '[]',
    missing_fields_json TEXT NOT NULL DEFAULT '[]',
    pipeline_stage      TEXT NOT NULL DEFAULT 'New'
                        CHECK (pipeline_stage IN ('New', 'Contacted', 'Replied', 'Won')),
    created_at          TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS outreach_drafts (
    id                  TEXT PRIMARY KEY,
    lead_id             TEXT NOT NULL REFERENCES leads(id) ON DELETE CASCADE,
    language            TEXT NOT NULL CHECK (language IN ('en', 'ta')),
    source              TEXT NOT NULL CHECK (source IN ('gemini', 'template')),
    subject             TEXT NOT NULL,
    body                TEXT NOT NULL,
    is_edited           INTEGER NOT NULL DEFAULT 0,
    updated_at          TEXT NOT NULL,
    UNIQUE(lead_id, language)
);

CREATE TABLE IF NOT EXISTS agent_events (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    search_id           TEXT NOT NULL REFERENCES searches(id) ON DELETE CASCADE,
    agent_name          TEXT NOT NULL CHECK (agent_name IN ('research','extraction','scoring','analysis','outreach')),
    status              TEXT NOT NULL CHECK (status IN ('pending','running','completed','fallback','error')),
    message             TEXT NOT NULL,
    payload_json        TEXT NOT NULL DEFAULT '{}',
    created_at          TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS http_cache (
    cache_key           TEXT PRIMARY KEY,
    url                 TEXT NOT NULL,
    status_code         INTEGER NOT NULL,
    body                TEXT NOT NULL,
    created_at          INTEGER NOT NULL,
    expires_at          INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS llm_cache (
    cache_key           TEXT PRIMARY KEY,
    model               TEXT NOT NULL,
    purpose             TEXT NOT NULL,
    response_text       TEXT NOT NULL,
    created_at          TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS customers (
    id                  TEXT PRIMARY KEY,
    created_at          TEXT NOT NULL,
    updated_at          TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS subscription_plans (
    id                  TEXT PRIMARY KEY,
    name                TEXT NOT NULL,
    amount              TEXT NOT NULL,
    billing_period      TEXT NOT NULL DEFAULT 'monthly',
    is_active           INTEGER NOT NULL DEFAULT 1,
    created_at          TEXT NOT NULL,
    updated_at          TEXT NOT NULL
);

INSERT OR IGNORE INTO subscription_plans (
    id, name, amount, billing_period, is_active, created_at, updated_at
) VALUES
    ('starter', 'Starter', '99.00', 'monthly', 1, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP),
    ('growth', 'Growth', '299.00', 'monthly', 1, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP),
    ('retail_pro', 'Retail Pro', '599.00', 'monthly', 1, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP);

CREATE TABLE IF NOT EXISTS payments (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id            TEXT NOT NULL UNIQUE,
    customer_id         TEXT NOT NULL REFERENCES customers(id),
    plan_id             TEXT NOT NULL REFERENCES subscription_plans(id),
    amount              TEXT NOT NULL,
    status              TEXT NOT NULL DEFAULT 'INITIATED'
                        CHECK (status IN ('INITIATED','PENDING','SUCCESS','FAILED','CANCELLED')),
    paytm_txn_id        TEXT,
    subscription_activated INTEGER NOT NULL DEFAULT 0,
    created_at          TEXT NOT NULL,
    updated_at          TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS subscriptions (
    customer_id         TEXT PRIMARY KEY REFERENCES customers(id),
    plan_id             TEXT NOT NULL REFERENCES subscription_plans(id),
    status              TEXT NOT NULL DEFAULT 'active'
                        CHECK (status IN ('active','expired')),
    started_at          TEXT NOT NULL,
    expires_at          TEXT NOT NULL,
    last_payment_order_id TEXT NOT NULL REFERENCES payments(order_id),
    updated_at           TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS subscription_renewals (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_id         TEXT NOT NULL REFERENCES customers(id),
    payment_order_id    TEXT NOT NULL UNIQUE REFERENCES payments(order_id),
    plan_id             TEXT NOT NULL REFERENCES subscription_plans(id),
    previous_expiry     TEXT,
    renewed_at          TEXT NOT NULL,
    new_expiry          TEXT NOT NULL,
    amount              TEXT NOT NULL,
    renewal_type        TEXT NOT NULL CHECK (renewal_type IN ('initial','renewal')),
    UNIQUE(customer_id, payment_order_id)
);

CREATE INDEX IF NOT EXISTS idx_leads_search_id ON leads(search_id);
CREATE INDEX IF NOT EXISTS idx_leads_score ON leads(score_total DESC);
CREATE INDEX IF NOT EXISTS idx_leads_stage ON leads(pipeline_stage);
CREATE INDEX IF NOT EXISTS idx_events_search_id ON agent_events(search_id);
CREATE INDEX IF NOT EXISTS idx_http_cache_expires ON http_cache(expires_at);
CREATE INDEX IF NOT EXISTS idx_payments_customer ON payments(customer_id);
CREATE INDEX IF NOT EXISTS idx_payments_status ON payments(status);
CREATE INDEX IF NOT EXISTS idx_subscriptions_expiry ON subscriptions(expires_at);
CREATE INDEX IF NOT EXISTS idx_renewals_customer ON subscription_renewals(customer_id);
"""


def get_db_path() -> Path:
    db_path = get_settings().resolved_db_path
    db_path.parent.mkdir(parents=True, exist_ok=True)
    return db_path


def _migrate_search_ownership(conn: sqlite3.Connection) -> None:
    """Add customer ownership without claiming historical searches."""

    columns = {
        row["name"]
        for row in conn.execute("PRAGMA table_info(searches)").fetchall()
    }

    if "customer_id" not in columns:
        conn.execute(
            """
            ALTER TABLE searches
            ADD COLUMN customer_id TEXT REFERENCES customers(id) ON DELETE CASCADE
            """
        )

    conn.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_searches_customer
        ON searches(customer_id)
        """
    )


def init_db() -> Path:
    db_path = get_db_path()
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row

    try:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.executescript(SCHEMA_SQL)
        _migrate_search_ownership(conn)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    return db_path


@contextmanager
def get_connection() -> Iterator[sqlite3.Connection]:
    db_path = get_db_path()
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")

    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
