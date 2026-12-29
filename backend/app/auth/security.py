from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from pwdlib import PasswordHash

from app.config.settings import get_settings


password_hash = PasswordHash.recommended()

JWT_ALGORITHM = "HS256"
AUTH_COOKIE_NAME = "opptrix_session"


def hash_password(password: str) -> str:
    """Hash a password using the recommended Argon2 configuration."""
    return password_hash.hash(password)


def verify_password(password: str, hashed_password: str) -> bool:
    """Verify a password against its stored hash."""
    return password_hash.verify(password, hashed_password)


def create_access_token(user_id: str) -> str:
    """Create a signed JWT with an expiration time."""
    settings = get_settings()

    if not settings.auth_secret_key.strip():
        raise RuntimeError(
            "AUTH_SECRET_KEY is missing. Configure it in backend/.env."
        )

    now = datetime.now(timezone.utc)
    expires = now + timedelta(
        minutes=settings.auth_token_expire_minutes
    )

    payload = {
        "sub": user_id,
        "iat": now,
        "exp": expires,
    }

    return jwt.encode(
        payload,
        settings.auth_secret_key,
        algorithm=JWT_ALGORITHM,
    )


def decode_access_token(token: str) -> dict[str, Any]:
    """Verify JWT signature and expiration."""
    settings = get_settings()

    if not settings.auth_secret_key.strip():
        raise RuntimeError("AUTH_SECRET_KEY is not configured.")

    return jwt.decode(
        token,
        settings.auth_secret_key,
        algorithms=[JWT_ALGORITHM],
    )


def cookie_settings() -> dict[str, Any]:
    """Return secure cookie attributes based on the application environment."""
    settings = get_settings()

    return {
        "key": AUTH_COOKIE_NAME,
        "httponly": True,
        "secure": settings.app_env.lower() == "production",
        # Frontend (Vercel) and API (Render) are different sites in production.
        "samesite": "none" if settings.app_env.lower() == "production" else "lax",
        "max_age": settings.auth_token_expire_minutes * 60,
        "path": "/",
    }
