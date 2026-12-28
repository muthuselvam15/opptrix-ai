import logging
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config.settings import get_settings
from app.db.database import init_db
from app.routers import config as config_router
from app.routers import leads as leads_router
from app.routers import outreach as outreach_router
from app.routers import searches as searches_router

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    init_db()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="OPPTRIX AI API",
        description="Discover Opportunities. Create Advantages. — Multi-agent lead discovery API.",
        version="0.2.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(config_router.router)
    app.include_router(searches_router.router)
    app.include_router(leads_router.router)
    app.include_router(outreach_router.router)

    @app.get("/api/health", tags=["health"])
    def health_check() -> dict:
        return {
            "status": "ok",
            "app": "OPPTRIX AI",
            "env": settings.app_env,
            "gemini_configured": bool(settings.gemini_api_key.strip()),
            "gemini_model": settings.gemini_model,
        }

    return app


app = create_app()
