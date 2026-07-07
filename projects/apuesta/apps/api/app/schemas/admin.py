from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from .common import CompetitionCode, MarketKey, MarketSupportLevel


class AdminAllowlistItem(BaseModel):
    model_config = ConfigDict(extra='forbid')
    id: int | None = None
    email: str
    role: str
    active: bool
    source: str
    created_at: datetime | None = None


class AdminAllowlistResponse(BaseModel):
    model_config = ConfigDict(extra='forbid')
    items: list[AdminAllowlistItem]


class AdminAllowlistUpsertRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    email: str = Field(min_length=3, max_length=320)
    role: str = Field(default='admin', min_length=1, max_length=32)
    active: bool = True


class SchedulerCycleStatusResponse(BaseModel):
    model_config = ConfigDict(extra='forbid')
    interval_minutes: int = Field(ge=1)
    last_run_at: datetime | None = None
    next_run_at: datetime | None = None
    last_error: str | None = None
    runs_completed: int = Field(ge=0)
    polling_tier: str | None = None
    backoff_active: bool = False
    effective_interval_minutes: int | None = Field(default=None, ge=1)
    last_selected_competitions: list[CompetitionCode] = Field(default_factory=list)
    last_event_budget: int = Field(default=0, ge=0)
    last_reason: str | None = None
    cycles_skipped_idle: int = Field(default=0, ge=0)
    cycles_skipped_fresh: int = Field(default=0, ge=0)
    cycles_backoff_active: int = Field(default=0, ge=0)
    last_events_deferred_budget: int = Field(default=0, ge=0)
    last_odds_snapshots_inserted_total: int = Field(default=0, ge=0)
    last_refresh_health_reasons: list[str] = Field(default_factory=list)


class SchedulerScopeResponse(BaseModel):
    model_config = ConfigDict(extra='forbid')
    competitions: list[CompetitionCode] = Field(default_factory=list)
    markets: list[str] = Field(default_factory=list)
    season: int = Field(ge=2000, le=2100)
    auto_refresh_on_start: bool = False


class SchedulerStatusResponse(BaseModel):
    model_config = ConfigDict(extra='forbid')
    running: bool
    scope: SchedulerScopeResponse
    matches: SchedulerCycleStatusResponse
    odds: SchedulerCycleStatusResponse


class VerificationStatus(str, Enum):
    PASS = 'PASS'
    WARN = 'WARN'
    FAIL = 'FAIL'


class AdminDataHealthMarketItem(BaseModel):
    model_config = ConfigDict(extra='forbid')
    market: MarketKey
    matches_with_odds: int = Field(default=0, ge=0)
    coverage_pct: float = Field(default=0.0, ge=0, le=1)
    last_snapshot_at: datetime | None = None


class AdminDataHealthCompetitionItem(BaseModel):
    model_config = ConfigDict(extra='forbid')
    competition: CompetitionCode
    season: int = Field(ge=2000, le=2100)
    matches_total: int = Field(default=0, ge=0)
    finished_matches: int = Field(default=0, ge=0)
    finished_with_xg: int = Field(default=0, ge=0)
    xg_coverage_pct: float = Field(default=0.0, ge=0, le=1)
    upcoming_matches: int = Field(default=0, ge=0)
    upcoming_with_odds: int = Field(default=0, ge=0)
    stale_scheduled_matches: int = Field(default=0, ge=0)
    odds_coverage_pct: float | None = Field(default=None, ge=0, le=1)
    health_score: float = Field(default=0.0, ge=0, le=1)
    health_status: VerificationStatus
    market_coverage: list[AdminDataHealthMarketItem] = Field(default_factory=list)
    last_football_sync: datetime | None = None
    last_odds_snapshot: datetime | None = None
    last_sportmonks_ingest: datetime | None = None


class AdminDataHealthResponse(BaseModel):
    model_config = ConfigDict(extra='forbid')
    generated_at: datetime
    season: int = Field(ge=2000, le=2100)
    competitions: list[CompetitionCode] = Field(default_factory=list)
    odds_lookback_hours: int = Field(ge=1)
    upcoming_window_days: int = Field(ge=1)
    items: list[AdminDataHealthCompetitionItem] = Field(default_factory=list)


class AdminDriftBookmakerItem(BaseModel):
    model_config = ConfigDict(extra='forbid')
    bookmaker: str = Field(min_length=1, max_length=64)
    matches_with_odds: int = Field(default=0, ge=0)
    coverage_pct: float = Field(default=0.0, ge=0, le=1)


class AdminDriftCompetitionItem(BaseModel):
    model_config = ConfigDict(extra='forbid')
    competition: CompetitionCode
    season: int = Field(ge=2000, le=2100)
    matches_in_window: int = Field(default=0, ge=0)
    matches_with_odds: int = Field(default=0, ge=0)
    previous_matches_with_odds: int = Field(default=0, ge=0)
    delta_matches_with_odds: int = 0
    delta_pct: float = 0.0
    coverage_pct: float = Field(default=0.0, ge=0, le=1)
    bookmaker_coverage: list[AdminDriftBookmakerItem] = Field(default_factory=list)
    status: VerificationStatus
    reasons: list[str] = Field(default_factory=list)
    competition_payload_degraded: bool = False
    mapping_coverage_low: bool = False
    provider_rate_limited: bool = False
    matches_present_but_no_odds: bool = False
    market_unavailable_count: int = Field(default=0, ge=0)
    bookmaker_empty_payload_count: int = Field(default=0, ge=0)
    provider_request_failure_count: int = Field(default=0, ge=0)
    coverage_degraded: bool = False


class AdminRefreshJobsDriftSummary(BaseModel):
    model_config = ConfigDict(extra='forbid')
    window_hours: int = Field(ge=1)
    total_jobs: int = Field(default=0, ge=0)
    partial_jobs: int = Field(default=0, ge=0)
    failed_jobs: int = Field(default=0, ge=0)
    partial_ratio: float = Field(default=0.0, ge=0, le=1)
    failed_ratio: float = Field(default=0.0, ge=0, le=1)


class AdminDriftMonitorResponse(BaseModel):
    model_config = ConfigDict(extra='forbid')
    generated_at: datetime
    season: int = Field(ge=2000, le=2100)
    competitions: list[CompetitionCode] = Field(default_factory=list)
    window_hours: int = Field(ge=1)
    refresh_jobs: AdminRefreshJobsDriftSummary
    items: list[AdminDriftCompetitionItem] = Field(default_factory=list)


class SourceStatusItem(BaseModel):
    model_config = ConfigDict(extra='forbid')
    competition: CompetitionCode
    football_data_last_sync: datetime | None
    odds_api_last_snapshot: datetime | None


class AdminStatusResponse(BaseModel):
    model_config = ConfigDict(extra='forbid')
    items: list[SourceStatusItem]


class AdminPipelineVerificationPhase(BaseModel):
    model_config = ConfigDict(extra='forbid')
    key: str = Field(min_length=1, max_length=64)
    label: str = Field(min_length=1, max_length=120)
    status: VerificationStatus
    summary: str = Field(min_length=1, max_length=280)
    details: dict[str, Any] = Field(default_factory=dict)
    recommendations: list[str] = Field(default_factory=list)


class AdminPipelineVerificationResponse(BaseModel):
    model_config = ConfigDict(extra='forbid')
    generated_at: datetime
    season: int = Field(ge=2000, le=2100)
    competitions: list[CompetitionCode] = Field(default_factory=list)
    odds_lookback_hours: int = Field(ge=1)
    overall_status: VerificationStatus
    phases: list[AdminPipelineVerificationPhase] = Field(default_factory=list)


class AdminOpsGateCheck(BaseModel):
    model_config = ConfigDict(extra='forbid')
    key: str = Field(min_length=1, max_length=64)
    status: VerificationStatus
    summary: str = Field(min_length=1, max_length=280)
    reasons: list[str] = Field(default_factory=list)


class AdminOpsGateResponse(BaseModel):
    model_config = ConfigDict(extra='forbid')
    generated_at: datetime
    season: int = Field(ge=2000, le=2100)
    competitions: list[CompetitionCode] = Field(default_factory=list)
    odds_lookback_hours: int = Field(ge=1)
    upcoming_window_days: int = Field(ge=1)
    drift_window_hours: int = Field(ge=24)
    overall_status: VerificationStatus
    reasons: list[str] = Field(default_factory=list)
    checks: list[AdminOpsGateCheck] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)


class AdminOddsMappingCandidate(BaseModel):
    model_config = ConfigDict(extra='forbid')
    team_id: int = Field(gt=0)
    official_name: str = Field(min_length=1, max_length=200)
    score: float = Field(ge=0, le=1)
    match_reason: str = Field(min_length=1, max_length=64)


class AdminOddsMappingIssue(BaseModel):
    model_config = ConfigDict(extra='forbid')
    source_team_name: str = Field(min_length=1, max_length=200)
    canonical_name: str = Field(default='', max_length=200)
    occurrences: int = Field(ge=1)
    not_found_count: int = Field(ge=0)
    ambiguous_count: int = Field(ge=0)
    example_leagues: list[str] = Field(default_factory=list)
    candidate_teams: list[AdminOddsMappingCandidate] = Field(default_factory=list)
    recommendation: str | None = Field(default=None, max_length=240)


class AdminOddsMatchLinkFailure(BaseModel):
    model_config = ConfigDict(extra='forbid')
    event_id: str = Field(min_length=1, max_length=128)
    inferred_competition: CompetitionCode | None = None
    league_name: str | None = Field(default=None, max_length=200)
    kickoff_utc: datetime
    home_team_name: str = Field(min_length=1, max_length=200)
    away_team_name: str = Field(min_length=1, max_length=200)
    home_team_id: int = Field(gt=0)
    away_team_id: int = Field(gt=0)


class AdminOddsMappingDebugResponse(BaseModel):
    model_config = ConfigDict(extra='forbid')
    generated_at: datetime
    season: int = Field(ge=2000, le=2100)
    competitions: list[CompetitionCode] = Field(default_factory=list)
    window_days: int = Field(ge=1, le=30)
    events_requested: int = Field(ge=0)
    events_in_scope: int = Field(ge=0)
    events_out_of_scope: int = Field(ge=0)
    events_mapping_failed: int = Field(ge=0)
    events_mapping_ambiguous: int = Field(ge=0)
    events_match_link_failed: int = Field(ge=0)
    events_mapped_to_match: int = Field(ge=0)
    warnings: list[str] = Field(default_factory=list)
    issues: list[AdminOddsMappingIssue] = Field(default_factory=list)
    match_link_failures: list[AdminOddsMatchLinkFailure] = Field(default_factory=list)


class AdminUnmappedTeamItem(BaseModel):
    model_config = ConfigDict(extra='forbid')
    source_team_name: str = Field(min_length=1, max_length=200)
    occurrences: int = Field(ge=1)
    last_seen_at: datetime
    mapped_team_id: int | None = Field(default=None, gt=0)
    mapped_team_name: str | None = Field(default=None, max_length=200)


class AdminUnmappedTeamsResponse(BaseModel):
    model_config = ConfigDict(extra='forbid')
    generated_at: datetime
    lookback_days: int = Field(ge=1, le=90)
    items: list[AdminUnmappedTeamItem] = Field(default_factory=list)


class AdminMarketReadinessGate(BaseModel):
    model_config = ConfigDict(extra='forbid')
    ready: bool
    reason: str = Field(min_length=1, max_length=120)


class AdminMarketReadinessEvidence(BaseModel):
    model_config = ConfigDict(extra='forbid')
    ingest_runs_with_market_payload: int = Field(default=0, ge=0)
    ingest_runs_with_market_snapshots: int = Field(default=0, ge=0)
    pricing_runs_with_market: int = Field(default=0, ge=0)
    settlement_runs_with_market: int = Field(default=0, ge=0)
    dry_run_reports_with_market: int = Field(default=0, ge=0)
    dry_run_reports_with_candidates: int = Field(default=0, ge=0)
    dry_run_reports_with_settlement_stub: int = Field(default=0, ge=0)


class AdminMarketReadiness(BaseModel):
    model_config = ConfigDict(extra='forbid')
    ingestion: AdminMarketReadinessGate
    pricing: AdminMarketReadinessGate
    settlement: AdminMarketReadinessGate
    all_gates_ready: bool
    ready_for_activation: bool
    blockers: list[str] = Field(default_factory=list)
    evidence: AdminMarketReadinessEvidence


class AdminMarketCatalogItem(BaseModel):
    model_config = ConfigDict(extra='forbid')
    key: str = Field(min_length=1, max_length=64)
    label: str = Field(min_length=1, max_length=120)
    group: str = Field(min_length=1, max_length=32)
    support_level: MarketSupportLevel
    selections: list[str] = Field(default_factory=list)
    requires_line: bool = False
    default_line: float | None = None
    configured_enabled: bool = False
    configured_activation_reason: str | None = Field(default=None, max_length=200)
    enabled: bool = False
    activation_reason: str | None = Field(default=None, max_length=200)
    readiness: AdminMarketReadiness


class AdminMarketCatalogResponse(BaseModel):
    model_config = ConfigDict(extra='forbid')
    generated_at: datetime
    experimental_markets_enabled: bool
    configured_experimental_markets: list[str] = Field(default_factory=list)
    items: list[AdminMarketCatalogItem] = Field(default_factory=list)


class TeamMapCreateRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    source: str = Field(min_length=2, max_length=64)
    source_name: str = Field(min_length=1, max_length=200)
    team_id: int = Field(gt=0)


class TeamMapResponse(BaseModel):
    model_config = ConfigDict(extra='forbid')
    id: int
    source: str
    source_name: str
    team_id: int


__all__ = [
    'AdminAllowlistItem',
    'AdminAllowlistResponse',
    'AdminAllowlistUpsertRequest',
    'AdminDataHealthCompetitionItem',
    'AdminDataHealthMarketItem',
    'AdminDataHealthResponse',
    'AdminDriftBookmakerItem',
    'AdminDriftCompetitionItem',
    'AdminDriftMonitorResponse',
    'AdminMarketCatalogItem',
    'AdminMarketCatalogResponse',
    'AdminMarketReadiness',
    'AdminMarketReadinessEvidence',
    'AdminMarketReadinessGate',
    'AdminOddsMappingCandidate',
    'AdminOddsMappingDebugResponse',
    'AdminOddsMappingIssue',
    'AdminOddsMatchLinkFailure',
    'AdminUnmappedTeamItem',
    'AdminUnmappedTeamsResponse',
    'AdminOpsGateCheck',
    'AdminOpsGateResponse',
    'AdminPipelineVerificationPhase',
    'AdminPipelineVerificationResponse',
    'AdminRefreshJobsDriftSummary',
    'AdminStatusResponse',
    'SchedulerCycleStatusResponse',
    'SchedulerStatusResponse',
    'SourceStatusItem',
    'TeamMapCreateRequest',
    'TeamMapResponse',
    'VerificationStatus',
]
