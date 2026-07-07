from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class CompetitionCode(str, Enum):
    WC = 'WC'
    PD = 'PD'
    CL = 'CL'
    EPL = 'EPL'


class MatchStatusOut(str, Enum):
    SCHEDULED = 'SCHEDULED'
    FINISHED = 'FINISHED'
    POSTPONED = 'POSTPONED'


class MarketKey(str, Enum):
    OU_0_5 = 'OU_0_5'
    OU_1_5 = 'OU_1_5'
    OU_2_5 = 'OU_2_5'
    OU_3_5 = 'OU_3_5'
    OU_4_5 = 'OU_4_5'
    CORNERS_OU_9_5 = 'CORNERS_OU_9_5'
    CARDS_OU_4_5 = 'CARDS_OU_4_5'
    MATCH_RESULT = 'MATCH_RESULT'
    BTTS = 'BTTS'
    DOUBLE_CHANCE = 'DOUBLE_CHANCE'


class MarketSupportLevel(str, Enum):
    production = 'production'
    experimental = 'experimental'


class Selection(str, Enum):
    OVER = 'OVER'
    UNDER = 'UNDER'
    HOME = 'HOME'
    DRAW = 'DRAW'
    AWAY = 'AWAY'
    YES = 'YES'
    NO = 'NO'
    HOME_DRAW = 'HOME_DRAW'
    DRAW_AWAY = 'DRAW_AWAY'
    HOME_AWAY = 'HOME_AWAY'


class BookmakerKey(str, Enum):
    stake = 'stake'
    betfair = 'betfair'
    winamax_es = 'winamax_es'


class OddsSource(str, Enum):
    manual = 'manual'
    api = 'api'


class ApiErrorBody(BaseModel):
    model_config = ConfigDict(extra='forbid')
    code: str
    message: str
    details: list[Any] = Field(default_factory=list)


class ApiErrorResponse(BaseModel):
    model_config = ConfigDict(extra='forbid')
    detail: str
    error: ApiErrorBody


class ProviderHealthResponse(BaseModel):
    model_config = ConfigDict(extra='forbid')
    provider: str = Field(min_length=1, max_length=64)
    configured: bool = False
    enabled: bool = False
    reason_disabled: str | None = Field(default=None, max_length=120)
    rate_limited: bool = False
    consecutive_failures: int = Field(default=0, ge=0)
    circuit_open: bool = False


class ProviderStatusResponse(ProviderHealthResponse):
    model_config = ConfigDict(extra='forbid')
    secondary_providers: list[ProviderHealthResponse] = Field(default_factory=list)


class HealthResponse(BaseModel):
    model_config = ConfigDict(extra='forbid')
    status: str
    database: str = 'ok'


__all__ = [
    'ApiErrorBody',
    'ApiErrorResponse',
    'BookmakerKey',
    'CompetitionCode',
    'HealthResponse',
    'MarketKey',
    'MarketSupportLevel',
    'MatchStatusOut',
    'OddsSource',
    'ProviderHealthResponse',
    'ProviderStatusResponse',
    'Selection',
]
