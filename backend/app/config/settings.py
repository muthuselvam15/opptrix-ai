
from functools import lru_cache
from pathlib import Path
import json

from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parents[2]  # backend/
INDUSTRIES_CONFIG_PATH = Path(__file__).resolve().parent / "industries.json"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Gemini (kept strictly on backend; never sent to frontend)
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.6-flash"

    # Paytm Payments (server-side credentials only)
    paytm_mid: str = ""
    paytm_merchant_key: str = ""
    paytm_environment: str = "staging"
    paytm_website: str = "WEBSTAGING"
    paytm_demo_mode: bool = True
    paytm_callback_url: str = "http://127.0.0.1:8000/api/payments/paytm/callback"
    frontend_url: str = "http://localhost:5173"

    # App & CORS
    app_env: str = "development"
    app_user_agent: str = "OPPTRIX-AI/0.1 (hackathon-prototype; contact@opptrix.example)"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Authentication
    auth_secret_key: str = ""
    auth_token_expire_minutes: int = 1440

    # OpenStreetMap (Nominatim + Overpass)
    nominatim_url: str = "https://nominatim.openstreetmap.org/search"
    overpass_url: str = "https://overpass-api.de/api/interpreter"
    overpass_fallback_urls: str = "https://overpass.private.coffee/api/interpreter"
    http_timeout_seconds: int = 12
    http_cache_ttl_seconds: int = 86400
    website_check_timeout_seconds: int = 5

    # Storage
    db_path: str = "data/opptrix.db"
    sample_csv_path: str = "data/sample_businesses.csv"
    min_live_results: int = 5

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def overpass_fallback_url_list(self) -> list[str]:
        """Configured HTTPS Overpass mirrors, excluding the primary endpoint."""
        primary = self.overpass_url.strip().rstrip("/")
        urls: list[str] = []
        for item in self.overpass_fallback_urls.split(","):
            url = item.strip().rstrip("/")
            if url.startswith("https://") and url != primary and url not in urls:
                urls.append(url)
        return urls

    @property
    def paytm_base_url(self) -> str:
        if self.paytm_environment.lower() == "production":
            return "https://securegw.paytm.in"
        return "https://securegw-stage.paytm.in"

    @property
    def resolved_db_path(self) -> Path:
        p = Path(self.db_path)
        return p if p.is_absolute() else BASE_DIR / p

    @property
    def resolved_sample_csv_path(self) -> Path:
        p = Path(self.sample_csv_path)
        return p if p.is_absolute() else BASE_DIR / p


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


@lru_cache(maxsize=1)
def load_industries_config() -> dict:
    with INDUSTRIES_CONFIG_PATH.open("r", encoding="utf-8") as f:
        return json.load(f)


def get_industry_by_id(industry_id: str) -> dict | None:
    target = industry_id.strip().lower()
    for item in load_industries_config().get("industries", []):
        if item["id"].lower() == target or item["label"].lower() == target:
            return item
    return None
