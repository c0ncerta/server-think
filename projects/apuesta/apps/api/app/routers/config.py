from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict

from app.core.settings import get_settings

router = APIRouter(prefix='/api/v1', tags=['config'])


class AppConfigResponse(BaseModel):
    model_config = ConfigDict(extra='forbid')
    manual_odds_enabled: bool
    experimental_markets_enabled: bool


@router.get('/config', response_model=AppConfigResponse)
def get_app_config() -> AppConfigResponse:
    settings = get_settings()
    return AppConfigResponse(
        manual_odds_enabled=settings.MANUAL_ODDS_ENABLED,
        experimental_markets_enabled=settings.EXPERIMENTAL_MARKETS_ENABLED,
    )
