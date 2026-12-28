from fastapi import APIRouter

from app.config.settings import load_industries_config
from app.schemas.models import IndustriesConfigResponse


router = APIRouter(prefix="/api/config", tags=["config"])


@router.get("/industries", response_model=IndustriesConfigResponse)
def get_industries() -> IndustriesConfigResponse:
    """Return configured industries, scoring weights, and tier thresholds."""
    return IndustriesConfigResponse(**load_industries_config())
