import uuid
from typing import Any, Optional

from app.db.database import get_connection
from app.db.repository import utc_now_iso


def ensure_auth_schema() -> None:
    """Create the authentication table without modifying existing records."""
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY,
                username TEXT NOT NULL COLLATE NOCASE UNIQUE,
                email TEXT NOT NULL COLLATE NOCASE UNIQUE,
                password_hash TEXT NOT NULL,
                customer_id TEXT NOT NULL UNIQUE
                    REFERENCES customers(id),
                is_active INTEGER NOT NULL DEFAULT 1
                    CHECK (is_active IN (0, 1)),
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_users_customer_id ON users(customer_id)"
        )


def create_user(
    username: str,
    email: str,
    password_hash: str,
) -> dict[str, Any]:
    """Create a user and their payment customer identity atomically."""
    ensure_auth_schema()

    now = utc_now_iso()
    user_id = str(uuid.uuid4())
    customer_id = str(uuid.uuid4())

    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO customers (id, created_at, updated_at)
            VALUES (?, ?, ?)
            """,
            (customer_id, now, now),
        )

        conn.execute(
            """
            INSERT INTO users (
                id, username, email, password_hash,
                customer_id, is_active, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, 1, ?, ?)
            """,
            (
                user_id,
                username.strip(),
                email.strip().lower(),
                password_hash,
                customer_id,
                now,
                now,
            ),
        )

        row = conn.execute(
            "SELECT * FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()

    return dict(row)


def get_user_by_credential(credential: str) -> Optional[dict[str, Any]]:
    """Find an account by username or email."""
    ensure_auth_schema()

    value = credential.strip()

    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT * FROM users
            WHERE username = ? COLLATE NOCASE
               OR email = ? COLLATE NOCASE
            LIMIT 1
            """,
            (value, value),
        ).fetchone()

    return dict(row) if row else None


def get_user_by_id(user_id: str) -> Optional[dict[str, Any]]:
    ensure_auth_schema()

    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()

    return dict(row) if row else None
