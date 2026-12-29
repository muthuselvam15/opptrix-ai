
import re
from typing import Any
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field, field_validator
from sqlite3 import IntegrityError

from app.auth.dependencies import get_current_user
from app.auth.security import (
    cookie_settings,
    create_access_token,
    hash_password,
    verify_password,
)
from app.config.settings import get_settings
from app.db.auth_repository import (
    create_user,
    get_user_by_credential,
)


router = APIRouter(
    prefix="/api/auth",
    tags=["Authentication"],
)


# -------------------------------------------------------------------
# Request schemas
# -------------------------------------------------------------------

class RegisterRequest(BaseModel):
    username: str = Field(min_length=3, max_length=32)
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=8, max_length=128)

    @field_validator("username")
    @classmethod
    def validate_username(cls, value: str) -> str:
        value = value.strip()

        if not re.fullmatch(r"[A-Za-z0-9_.-]{3,32}", value):
            raise ValueError(
                "Username must contain 3-32 letters, numbers, "
                "underscores, dots or hyphens."
            )

        return value

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        value = value.strip().lower()

        if not re.fullmatch(
            r"[^@\s]+@[^@\s]+\.[^@\s]+",
            value,
        ):
            raise ValueError("Enter a valid email address.")

        return value

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Password cannot be empty.")

        return value


class LoginRequest(BaseModel):
    credential: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=128)

    @field_validator("credential")
    @classmethod
    def clean_credential(cls, value: str) -> str:
        value = value.strip()

        if not value:
            raise ValueError("Username or email is required.")

        return value


# -------------------------------------------------------------------
# Origin validation
# -------------------------------------------------------------------

def validate_origin(request: Request) -> None:
    """
    Allow configured frontend origins and same-origin backend requests.
    Reject other browser-supplied origins.
    """
    origin = request.headers.get("origin")

    # Non-browser clients may omit Origin.
    if not origin:
        return

    origin = origin.rstrip("/")

    settings = get_settings()

    allowed_origins = set(settings.cors_origin_list)

    frontend_origin = urlsplit(settings.frontend_url)

    if frontend_origin.scheme and frontend_origin.netloc:
        allowed_origins.add(
            f"{frontend_origin.scheme}://{frontend_origin.netloc}"
        )

    # Permit Swagger UI and other same-origin backend pages.
    request_origin = (
        f"{request.url.scheme}://{request.url.netloc}"
    )

    allowed_origins.add(request_origin)

    if origin not in allowed_origins:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Request origin is not allowed.",
        )


# -------------------------------------------------------------------
# Helpers
# -------------------------------------------------------------------

def public_user(user: dict[str, Any]) -> dict[str, Any]:
    """Return safe account information without password hashes."""
    return {
        "id": user["id"],
        "username": user["username"],
        "email": user["email"],
        "customer_id": user["customer_id"],
        "is_active": bool(user["is_active"]),
        "created_at": user["created_at"],
    }


def create_session(response: Response, user: dict[str, Any]) -> None:
    """Issue authenticated HttpOnly JWT session cookie."""
    token = create_access_token(user["id"])

    response.set_cookie(
        value=token,
        **cookie_settings(),
    )


# -------------------------------------------------------------------
# POST /api/auth/register
# -------------------------------------------------------------------

@router.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
)
def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
) -> dict[str, Any]:

    validate_origin(request)

    password_digest = hash_password(payload.password)

    try:
        user = create_user(
            username=payload.username,
            email=payload.email,
            password_hash=password_digest,
        )

    except IntegrityError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Username or email is already registered.",
        )

    create_session(response, user)

    return {
        "message": "Registration successful.",
        "user": public_user(user),
    }


# -------------------------------------------------------------------
# POST /api/auth/login
# -------------------------------------------------------------------

@router.post("/login")
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
) -> dict[str, Any]:

    validate_origin(request)

    user = get_user_by_credential(payload.credential)

    if not user or not verify_password(
        payload.password,
        user["password_hash"],
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username/email or password.",
        )

    if not user.get("is_active"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account is inactive.",
        )

    create_session(response, user)

    return {
        "message": "Login successful.",
        "user": public_user(user),
    }


# -------------------------------------------------------------------
# GET /api/auth/me
# -------------------------------------------------------------------

@router.get("/me")
def get_me(
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:

    return {
        "authenticated": True,
        "user": public_user(current_user),
    }


# -------------------------------------------------------------------
# POST /api/auth/logout
# -------------------------------------------------------------------

@router.post("/logout")
def logout(
    request: Request,
    response: Response,
) -> dict[str, str]:

    validate_origin(request)

    cookie = cookie_settings()

    response.delete_cookie(
        key=cookie["key"],
        path=cookie["path"],
        secure=cookie["secure"],
        httponly=cookie["httponly"],
        samesite=cookie["samesite"],
    )

    return {
        "message": "Logout successful.",
    }
