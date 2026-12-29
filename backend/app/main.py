
import logging
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config.settings import get_settings
from app.db.database import init_db
from app.db.auth_repository import ensure_auth_schema

from app.routers import config as config_router
from app.routers import chat as chat_router
from app.routers import leads as leads_router
from app.routers import outreach as outreach_router
from app.routers import payments as payments_router
from app.routers import searches as searches_router
from app.routers import auth as auth_router


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    # Initialize existing application database tables.
    init_db()

    # Initialize authentication tables after customers exists.
    ensure_auth_schema()

    logging.info("Database initialization completed.")
    logging.info("Authentication schema initialized.")

    yield


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title="OPPTRIX AI API",
        description=(
            "Discover Opportunities. Create Advantages. "
            "Multi-agent lead discovery API."
        ),
        version="0.2.0",
        lifespan=lifespan,
    )

    # CORS configuration
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Existing application routers
    app.include_router(config_router.router)
    app.include_router(chat_router.router)
    app.include_router(searches_router.router)
    app.include_router(leads_router.router)
    app.include_router(outreach_router.router)
    app.include_router(payments_router.router)

    # Authentication router
    app.include_router(auth_router.router)

    @app.get("/api/health", tags=["health"])
    def health_check() -> dict:
        return {
            "status": "ok",
            "app": "OPPTRIX AI",
            "env": settings.app_env,
            "gemini_configured": bool(
                settings.gemini_api_key.strip()
            ),
            "gemini_model": settings.gemini_model,
        }

    return app


app = create_app()
