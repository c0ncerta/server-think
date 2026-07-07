from __future__ import annotations

from datetime import datetime
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field

from .common import CompetitionCode, MarketKey


class RefreshRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    competitions: list[CompetitionCode] = Field(min_length=1)
    season: int = Field(ge=2000, le=2100)
    markets: list[MarketKey] = Field(min_length=1)
    refresh_matches: bool = True
    refresh_xg: bool = True
    refresh_odds: bool = True
    persist_diagnostics: bool = True


class RefreshSummaryItem(BaseModel):
    model_config = ConfigDict(extra='forbid')
    competition: CompetitionCode
    matches_upserted: int = 0
    odds_snapshots_inserted: int = 0
    last_synced_at: datetime | None = None


class RefreshHealthSummary(BaseModel):
    model_config = ConfigDict(extra='forbid')
    is_partial: bool = False
    critical_reasons: list[str] = Field(default_factory=list)
    degraded_competitions: list[CompetitionCode] = Field(default_factory=list)
    football_data_payload_incomplete_count: int = Field(default=0, ge=0)
    odds_mapping_miss_count: int = Field(default=0, ge=0)
    odds_rate_limited: bool = False
    odds_events_in_scope: int = Field(default=0, ge=0)
    odds_events_matched: int = Field(default=0, ge=0)
    odds_snapshots_inserted_total: int = Field(default=0, ge=0)
    odds_market_unavailable_count: int = Field(default=0, ge=0)
    odds_bookmaker_empty_payload_count: int = Field(default=0, ge=0)
    odds_provider_request_failure_count: int = Field(default=0, ge=0)
    odds_events_partial_insertion_count: int = Field(default=0, ge=0)
    tolerable_warning_count: int = Field(default=0, ge=0)


class RefreshResponse(BaseModel):
    model_config = ConfigDict(extra='forbid')
    items: list[RefreshSummaryItem]
    refreshed_at: datetime
    warnings: list[str] = Field(default_factory=list)
    diagnostics: dict[str, dict[str, int]] = Field(default_factory=dict)
    diagnostics_version: str = 'v1'
    diagnostics_summary: dict[str, int] = Field(default_factory=dict)
    diagnostics_run_id: int | None = Field(default=None, gt=0)
    refresh_health: RefreshHealthSummary = Field(default_factory=RefreshHealthSummary)


class RefreshJobStatus(str, Enum):
    queued = 'queued'
    running = 'running'
    succeeded = 'succeeded'
    partial = 'partial'
    failed = 'failed'


class RefreshJobCreateResponse(BaseModel):
    model_config = ConfigDict(extra='forbid')
    job_id: int = Field(gt=0)
    status: RefreshJobStatus
    created_at: datetime


class RefreshJobResponse(BaseModel):
    model_config = ConfigDict(extra='forbid')
    job_id: int = Field(gt=0)
    status: RefreshJobStatus
    created_at: datetime
    started_at: datetime | None = None
    finished_at: datetime | None = None
    request: RefreshRequest
    result: RefreshResponse | None = None
    error: str | None = None


__all__ = [
    'RefreshHealthSummary',
    'RefreshJobCreateResponse',
    'RefreshJobResponse',
    'RefreshJobStatus',
    'RefreshRequest',
    'RefreshResponse',
    'RefreshSummaryItem',
]
