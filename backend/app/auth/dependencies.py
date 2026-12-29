from typing import Any
from urllib.parse import urlsplit

from fastapi import HTTPException, Request, status
from jwt import InvalidTokenError

from app.auth.security import AUTH_COOKIE_NAME, decode_access_token
from app.config.settings import get_settings
from app.db.auth_repository import get_user_by_id


def _validate_request_origin(request: Request) -> None:
    """Reject browser requests from origins outside the configured frontend allowlist."""
    origin = request.headers.get("origin")
    if not origin:
        # Non-browser clients commonly omit Origin; cookie auth remains mandatory.
        return

    settings = get_settings()
    allowed = {
        item.rstrip("/")
        for item in [
            *settings.cors_origin_list,
            settings.frontend_url,
        ]
        if item and item.strip()
    }

    if origin.rstrip("/") not in allowed:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Request origin is not allowed.",
        )


def get_current_user(request: Request) -> dict[str, Any]:
    """Resolve the authenticated user from the HttpOnly session cookie."""

    _validate_request_origin(request)

    token = request.cookies.get(AUTH_COOKIE_NAME)

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )

    try:
        payload = decode_access_token(token)
    except InvalidTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session.",
        )

    user_id = payload.get("sub")

    if not isinstance(user_id, str) or not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid session identity.",
        )

    user = get_user_by_id(user_id)

    if not user or not user.get("is_active"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account is unavailable.",
        )

    return user
