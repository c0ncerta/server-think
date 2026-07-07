from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class UserBetCreateItem(BaseModel):
    model_config = ConfigDict(extra='forbid')
    match_id: int = Field(gt=0)
    home_team: str = Field(min_length=1, max_length=200)
    away_team: str = Field(min_length=1, max_length=200)
    kickoff_utc: datetime
    market: str = Field(min_length=1, max_length=32)
    selection: str = Field(min_length=1, max_length=16)
    odds: float = Field(gt=1)
    fair_odds: float = Field(gt=0)
    ev_pct: float
    edge_pct: float
    confidence: str = Field(min_length=1, max_length=16)
    stake: float = Field(gt=0)


class UserBetsCreateRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    confirmation_id: str = Field(min_length=1, max_length=64)
    confirmed_at: datetime
    items: list[UserBetCreateItem] = Field(min_length=1, max_length=20)


class UserBetsCreateResponse(BaseModel):
    model_config = ConfigDict(extra='forbid')
    confirmation_id: str
    created_count: int
    confirmed_at: datetime


class UserBetOut(BaseModel):
    model_config = ConfigDict(extra='forbid')
    id: int
    confirmation_id: str
    match_id: int
    home_team: str
    away_team: str
    kickoff_utc: datetime
    market: str
    selection: str
    odds: float
    fair_odds: float
    ev_pct: float
    edge_pct: float
    confidence: str
    stake: float
    confirmed_at: datetime
    settled: bool
    won: bool | None
    home_goals: int | None
    away_goals: int | None
    settled_at: datetime | None
    profit: float | None
    skip_reason: str | None


class UserBetsListResponse(BaseModel):
    model_config = ConfigDict(extra='forbid')
    items: list[UserBetOut]
    total: int


class UserBetsPnLSummary(BaseModel):
    model_config = ConfigDict(extra='forbid')
    total_bets: int
    settled_bets: int
    pending_bets: int
    wins: int
    losses: int
    win_rate: float
    total_staked: float
    total_profit: float
    roi_pct: float
    best_profit: float
    worst_loss: float


class UserBetsPnLResponse(BaseModel):
    model_config = ConfigDict(extra='forbid')
    summary: UserBetsPnLSummary


__all__ = [
    'UserBetCreateItem',
    'UserBetOut',
    'UserBetsCreateRequest',
    'UserBetsCreateResponse',
    'UserBetsListResponse',
    'UserBetsPnLResponse',
    'UserBetsPnLSummary',
]
