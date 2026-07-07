from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from .common import CompetitionCode


class MatchModelInfo(BaseModel):
    model_config = ConfigDict(extra='forbid')
    lambda_home: float
    lambda_away: float
    lambda_total: float
    basis: str


class PricingInfo(BaseModel):
    model_config = ConfigDict(extra='forbid')
    model_prob: float = Field(ge=0, le=1)
    model_fair_odds: float = Field(gt=0)
    market_prob_no_vig: float | None = None
    market_fair_odds: float | None = None
    best_available_odds: float | None = None
    best_bookmaker: str | None = None
    consensus_prob: float | None = None
    consensus_fair_odds: float | None = None
    num_bookmakers: int = 0
    blended_prob: float = Field(ge=0, le=1)
    blended_fair_odds: float = Field(gt=0)
    raw_edge: float
    blended_edge: float
    ev_model: float
    ev_blended: float
    mispricing_score: float = Field(ge=0, le=1)
    uncertainty_score: float = Field(ge=0, le=1)
    stale_odds_flag: bool = False
    odds_age_minutes: float | None = None
    data_quality_score: float = Field(ge=0, le=1)
    mapping_confidence: float = Field(ge=0, le=1)
    source_completeness: float = Field(ge=0, le=1)
    sample_home: int = Field(default=0, ge=0)
    sample_away: int = Field(default=0, ge=0)
    sample_min: int = Field(default=0, ge=0)
    has_xg: bool = True
    shrinkage_applied: bool = False
    xg_fallback_applied: bool = False
    goal_feature_quality: str = Field(default='UNKNOWN', min_length=1, max_length=64)
    odds_source_mix: str = 'none'
    manual_bookmakers: int = Field(default=0, ge=0)
    api_bookmakers: int = Field(default=0, ge=0)
    market_reference_method: str = 'none'
    consensus_method: str = 'none'
    incomplete_market_bookmakers: int = Field(default=0, ge=0)
    rationale: list[str] = Field(default_factory=list)


class RiskInfo(BaseModel):
    model_config = ConfigDict(extra='forbid')
    kelly_raw: float = Field(ge=0)
    kelly_adjusted: float = Field(ge=0)
    kelly_capped: float = Field(ge=0)
    stake_units: float = Field(ge=0)
    market_structure_penalty: float = Field(default=0.0, ge=0, le=1)
    cap_active: bool = False
    cap_reasons: list[str] = Field(default_factory=list)


class EnhancedMarketOpportunityItem(BaseModel):
    model_config = ConfigDict(extra='forbid')
    market: str
    selection: str
    line: float | None = None
    pricing: PricingInfo
    risk: RiskInfo
    composite_score: float = Field(ge=0, le=1)
    risk_flags: list[str] = Field(default_factory=list)
    skip_reasons: list[str] = Field(default_factory=list)
    confidence: str


class MatchOddsAvailability(BaseModel):
    model_config = ConfigDict(extra='forbid')
    status: str = Field(min_length=1, max_length=64)
    requested_bookmaker: str = Field(min_length=1, max_length=64)
    available_bookmakers: list[str] = Field(default_factory=list)
    available_markets: list[str] = Field(default_factory=list)
    message: str = Field(min_length=1)


class EnhancedMatchAnalysisItem(BaseModel):
    model_config = ConfigDict(extra='forbid')
    match_id: int
    kickoff_utc: datetime
    competition: CompetitionCode
    home_team: str
    away_team: str
    model_name: str
    model: MatchModelInfo
    odds_availability: MatchOddsAvailability
    opportunities: list[EnhancedMarketOpportunityItem]
    skipped_opportunities: list[EnhancedMarketOpportunityItem] = Field(default_factory=list)
    best_bet: EnhancedMarketOpportunityItem | None = None
    opportunities_count: int = 0


class EnhancedMatchAnalysisResponse(BaseModel):
    model_config = ConfigDict(extra='forbid')
    matches: list[EnhancedMatchAnalysisItem]
    total_opportunities: int = 0
    total_skipped: int = 0
    skipped_insufficient_data: int = 0
    model_name: str
    xg_fallback_mode: str


__all__ = [
    'EnhancedMarketOpportunityItem',
    'EnhancedMatchAnalysisItem',
    'EnhancedMatchAnalysisResponse',
    'MatchModelInfo',
    'MatchOddsAvailability',
    'PricingInfo',
    'RiskInfo',
]
