
from typing import Any

from fastapi import HTTPException, Request, status
from jwt import InvalidTokenError

from app.auth.security import AUTH_COOKIE_NAME, decode_access_token
from app.db.auth_repository import get_user_by_id


def get_current_user(request: Request) -> dict[str, Any]:
    """Resolve the authenticated user from the HttpOnly session cookie."""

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
