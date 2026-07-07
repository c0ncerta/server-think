from __future__ import annotations

from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .common import CompetitionCode


class SportmonksBackfillRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    competitions: list[CompetitionCode] = Field(
        default_factory=lambda: [CompetitionCode.WC, CompetitionCode.PD, CompetitionCode.CL, CompetitionCode.EPL],
        min_length=1,
    )
    season_from: int = Field(ge=2000, le=2100)
    season_to: int = Field(ge=2000, le=2100)
    incremental: bool = True
    lookback_days: int = Field(default=21, ge=0, le=365)
    overwrite_existing: bool | None = None

    @model_validator(mode='after')
    def _validate_window(self) -> 'SportmonksBackfillRequest':
        if self.season_to < self.season_from:
            raise ValueError('season_to must be greater than or equal to season_from')
        return self


class SportmonksBackfillItem(BaseModel):
    model_config = ConfigDict(extra='forbid')
    competition: CompetitionCode
    season: int = Field(ge=2000, le=2100)
    fetch_from: date
    fetch_to: date
    rows_received: int = Field(default=0, ge=0)
    raw_rows_upserted: int = Field(default=0, ge=0)
    metric_rows_upserted: int = Field(default=0, ge=0)
    rows_without_xg: int = Field(default=0, ge=0)
    rows_applied: int = Field(default=0, ge=0)


class SportmonksBackfillResponse(BaseModel):
    model_config = ConfigDict(extra='forbid')
    started_at: datetime
    finished_at: datetime
    items: list[SportmonksBackfillItem] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    diagnostics: dict[str, dict[str, int]] = Field(default_factory=dict)
    diagnostics_version: str = 'v1'
    diagnostics_summary: dict[str, int] = Field(default_factory=dict)


class IngestDiagnosticsCatalogKey(BaseModel):
    model_config = ConfigDict(extra='forbid')
    key: str = Field(min_length=1, max_length=128)
    label: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=500)


class IngestDiagnosticsCatalogResponse(BaseModel):
    model_config = ConfigDict(extra='forbid')
    diagnostics_version: str = Field(min_length=1, max_length=32)
    stable_summary_keys: list[IngestDiagnosticsCatalogKey] = Field(default_factory=list)
    raw_dynamic_key_patterns: list[str] = Field(default_factory=list)


class IngestDiagnosticsRunSummary(BaseModel):
    model_config = ConfigDict(extra='forbid')
    id: int = Field(gt=0)
    refreshed_at: datetime
    created_at: datetime
    diagnostics_version: str = Field(min_length=1, max_length=32)
    season: int = Field(ge=2000)
    competitions: list[str] = Field(default_factory=list)
    markets: list[str] = Field(default_factory=list)
    refresh_matches: bool
    refresh_odds: bool
    warnings_count: int = Field(ge=0)
    matches_upserted_total: int = Field(ge=0)
    odds_snapshots_inserted_total: int = Field(ge=0)
    odds_discard_total: int = Field(ge=0)
    odds_rate_limited_runs: int = Field(ge=0)


class AdminIngestDiagnosticsRunsResponse(BaseModel):
    model_config = ConfigDict(extra='forbid')
    items: list[IngestDiagnosticsRunSummary]


class AdminIngestDiagnosticsRunDetailResponse(BaseModel):
    model_config = ConfigDict(extra='forbid')
    summary: IngestDiagnosticsRunSummary
    warnings: list[str] = Field(default_factory=list)
    diagnostics_summary: dict[str, int] = Field(default_factory=dict)
    diagnostics: dict[str, dict[str, int]] = Field(default_factory=dict)


class AdminIngestDiagnosticsPurgeResponse(BaseModel):
    model_config = ConfigDict(extra='forbid')
    retention_days: int = Field(ge=1)
    cutoff_utc: datetime
    diagnostics_version: str | None = None
    dry_run: bool
    matched_rows: int = Field(ge=0)
    deleted_rows: int = Field(ge=0)


class EvaluationReportSummary(BaseModel):
    model_config = ConfigDict(extra='forbid')
    id: int = Field(gt=0)
    report_type: str = Field(min_length=1, max_length=64)
    generated_at: datetime
    created_at: datetime
    window_from: datetime
    window_to: datetime
    entry_hours_before_kickoff: float = Field(ge=0)
    competitions: list[str] = Field(default_factory=list)
    matches_considered: int = Field(ge=0)
    picks: int = Field(ge=0)
    hit_rate: float
    roi_pct: float
    avg_clv_proxy_pct: float


class AdminEvaluationReportsResponse(BaseModel):
    model_config = ConfigDict(extra='forbid')
    items: list[EvaluationReportSummary]


class AdminEvaluationReportsPurgeResponse(BaseModel):
    model_config = ConfigDict(extra='forbid')
    retention_days: int = Field(ge=1)
    cutoff_utc: datetime
    report_type: str | None = Field(default=None, min_length=1, max_length=64)
    dry_run: bool
    matched_rows: int = Field(ge=0)
    deleted_rows: int = Field(ge=0)


class AdminEvaluationReportDetailResponse(BaseModel):
    model_config = ConfigDict(extra='forbid')
    summary: EvaluationReportSummary
    settlement_skip_reasons: dict[str, int] = Field(default_factory=dict)
    report: dict[str, Any]


__all__ = [
    'AdminEvaluationReportDetailResponse',
    'AdminEvaluationReportsPurgeResponse',
    'AdminEvaluationReportsResponse',
    'AdminIngestDiagnosticsPurgeResponse',
    'AdminIngestDiagnosticsRunDetailResponse',
    'AdminIngestDiagnosticsRunsResponse',
    'EvaluationReportSummary',
    'IngestDiagnosticsCatalogKey',
    'IngestDiagnosticsCatalogResponse',
    'IngestDiagnosticsRunSummary',
    'SportmonksBackfillItem',
    'SportmonksBackfillRequest',
    'SportmonksBackfillResponse',
]
