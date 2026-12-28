import sqlite3
from pathlib import Path
from contextlib import contextmanager
from typing import Iterator

from app.config.settings import get_settings


SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS searches (
    id                  TEXT PRIMARY KEY,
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
    -- Deterministic Scoring (max 100: need 40, fit 30, contact 20, completeness 10)
    score_total         INTEGER NOT NULL DEFAULT 0,
    score_tier          TEXT NOT NULL CHECK (score_tier IN ('High', 'Medium', 'Low')),
    score_receipt_json  TEXT NOT NULL DEFAULT '[]',
    -- AI Analysis (batched top-5 Gemini call, cached; template fallback labelled)
    analysis_source     TEXT NOT NULL DEFAULT 'not_run' CHECK (analysis_source IN ('gemini', 'template', 'not_run')),
    analysis_summary    TEXT NOT NULL DEFAULT 'Not available',
    opportunities_json  TEXT NOT NULL DEFAULT '[]',
    missing_fields_json TEXT NOT NULL DEFAULT '[]',
    -- Pipeline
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

CREATE INDEX IF NOT EXISTS idx_leads_search_id ON leads(search_id);
CREATE INDEX IF NOT EXISTS idx_leads_score ON leads(score_total DESC);
CREATE INDEX IF NOT EXISTS idx_leads_stage ON leads(pipeline_stage);
CREATE INDEX IF NOT EXISTS idx_events_search_id ON agent_events(search_id);
CREATE INDEX IF NOT EXISTS idx_http_cache_expires ON http_cache(expires_at);
"""


def get_db_path() -> Path:
    db_path = get_settings().resolved_db_path
    db_path.parent.mkdir(parents=True, exist_ok=True)
    return db_path


def init_db() -> Path:
    db_path = get_db_path()
    conn = sqlite3.connect(str(db_path))
    try:
        conn.executescript(SCHEMA_SQL)
        conn.commit()
    finally:
        conn.close()
    return db_path


@contextmanager
def get_connection() -> Iterator[sqlite3.Connection]:
    db_path = get_db_path()
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
