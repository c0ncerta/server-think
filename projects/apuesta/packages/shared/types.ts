/* ---------- Enums / Literals ---------- */

export type CompetitionCode = 'WC' | 'PD' | 'CL' | 'EPL';
export type MarketKey = 'OU_0_5' | 'OU_1_5' | 'OU_2_5' | 'OU_3_5' | 'OU_4_5' | 'CORNERS_OU_9_5' | 'CARDS_OU_4_5' | 'MATCH_RESULT' | 'BTTS' | 'DOUBLE_CHANCE';
export type BookmakerKey = 'stake' | 'betfair' | 'winamax_es';
export type OddsSource = 'manual' | 'api';
export type Selection = 'OVER' | 'UNDER' | 'HOME' | 'DRAW' | 'AWAY' | 'YES' | 'NO' | 'HOME_DRAW' | 'DRAW_AWAY' | 'HOME_AWAY';
export type Confidence = 'HIGH' | 'MEDIUM' | 'LOW';

export interface ProviderHealth {
  provider: string;
  configured: boolean;
  enabled: boolean;
  reason_disabled: string | null;
  rate_limited: boolean;
  consecutive_failures: number;
  circuit_open: boolean;
}

export interface ProviderStatus extends ProviderHealth {
  secondary_providers: ProviderHealth[];
}

export interface AppConfigResponse {
  manual_odds_enabled: boolean;
  experimental_markets_enabled: boolean;
}

export interface AuthCodeRequest {
  email: string;
}

export interface AuthCodeRequestResponse {
  ok: boolean;
  message: string;
}

export interface AuthCodeVerifyRequest {
  email: string;
  code: string;
}

export interface AuthCodeVerifyResponse {
  email: string;
  role: string;
}

export interface ApiErrorBody {
  code: string;
  message: string;
  details: unknown[];
}

export interface ApiErrorResponse {
  detail: string;
  error: ApiErrorBody;
}

export interface AdminAllowlistItem {
  id: number | null;
  email: string;
  role: string;
  active: boolean;
  source: string;
  created_at: string | null;
}

export interface AdminAllowlistResponse {
  items: AdminAllowlistItem[];
}

export interface AdminAllowlistUpsertRequest {
  email: string;
  role: string;
  active: boolean;
}

export interface TrafficSite {
  key: string;
  label: string;
}

export interface TrafficTopMetricItem {
  value: string;
  count: number;
}

export interface TrafficEventItem {
  id: number;
  site_key: string;
  timestamp: string;
  source: string;
  event: string;
  outcome: string;
  method: string | null;
  path: string | null;
  client_ip: string | null;
  user_agent: string | null;
  email: string | null;
  status_code: number | null;
  perimeter_gate: boolean;
  meta: Record<string, unknown>;
}

export interface TrafficSummaryResponse {
  generated_at: string;
  site_key: string;
  window_hours: number;
  total_events: number;
  unique_ips: number;
  denied_events: number;
  rate_limited_events: number;
  top_paths: TrafficTopMetricItem[];
  top_ips: TrafficTopMetricItem[];
  top_events: TrafficTopMetricItem[];
  top_outcomes: TrafficTopMetricItem[];
}

export interface TrafficEventsResponse {
  generated_at: string;
  site_key: string;
  window_hours: number;
  limit: number;
  total: number;
  items: TrafficEventItem[];
}

export interface TrafficPurgeResponse {
  retention_days: number;
  matched_rows: number;
  deleted_rows: number;
  dry_run: boolean;
}

export interface SchedulerCycleStatusResponse {
  interval_minutes: number;
  last_run_at: string | null;
  next_run_at: string | null;
  last_error: string | null;
  runs_completed: number;
}

export interface SchedulerScopeResponse {
  competitions: CompetitionCode[];
  markets: string[];
  season: number;
  auto_refresh_on_start: boolean;
}

export interface SchedulerStatusResponse {
  running: boolean;
  scope: SchedulerScopeResponse;
  matches: SchedulerCycleStatusResponse;
  odds: SchedulerCycleStatusResponse;
}

/* ---------- Calendar ---------- */

export interface CalendarItem {
  match_id: number;
  external_id: string;
  competition: CompetitionCode;
  competition_name: string;
  kickoff_utc: string;
  status: 'SCHEDULED' | 'FINISHED' | 'POSTPONED';
  matchday: number | null;
  home_team: string;
  away_team: string;
  home_goals: number | null;
  away_goals: number | null;
  home_crest: string | null;
  away_crest: string | null;
}

export interface CalendarResponse {
  items: CalendarItem[];
}

/* ---------- H2H ---------- */

export interface H2HItem {
  match_id: number;
  kickoff_utc: string;
  competition: CompetitionCode;
  competition_name: string;
  home_team: string;
  away_team: string;
  home_goals: number | null;
  away_goals: number | null;
  home_crest: string | null;
  away_crest: string | null;
}

export interface H2HResponse {
  items: H2HItem[];
}

/* ---------- Tournaments ---------- */

export interface TournamentStandingTeam {
  position: number;
  team: string;
  crest: string | null;
  played: number;
  won: number;
  drawn: number;
  lost: number;
  goals_for: number;
  goals_against: number;
  goal_difference: number;
  points: number;
}

export interface TournamentStandingGroup {
  group: string;
  teams: TournamentStandingTeam[];
}

export interface TournamentOverviewResponse {
  competition: CompetitionCode;
  competition_name: string;
  season: number;
  generated_at: string;
  standings_source: string;
  groups: TournamentStandingGroup[];
  matches: CalendarItem[];
  warnings: string[];
}

/* ---------- Match Analysis ---------- */

export interface MatchModelInfo {
  lambda_home: number;
  lambda_away: number;
  lambda_total: number;
  basis: string;
}

export interface PricingInfo {
  model_prob: number;
  model_fair_odds: number;
  market_prob_no_vig: number | null;
  market_fair_odds: number | null;
  best_available_odds: number | null;
  best_bookmaker: string | null;
  consensus_prob: number | null;
  consensus_fair_odds: number | null;
  num_bookmakers: number;
  blended_prob: number;
  blended_fair_odds: number;
  raw_edge: number;
  blended_edge: number;
  ev_model: number;
  ev_blended: number;
  mispricing_score: number;
  uncertainty_score: number;
  stale_odds_flag: boolean;
  odds_age_minutes: number | null;
  data_quality_score: number;
  mapping_confidence: number;
  source_completeness: number;
  sample_home: number;
  sample_away: number;
  sample_min: number;
  has_xg: boolean;
  shrinkage_applied: boolean;
  xg_fallback_applied: boolean;
  goal_feature_quality: string;
  odds_source_mix: string;
  manual_bookmakers: number;
  api_bookmakers: number;
  market_reference_method: string;
  consensus_method: string;
  incomplete_market_bookmakers: number;
  rationale: string[];
}

export interface RiskInfo {
  kelly_raw: number;
  kelly_adjusted: number;
  kelly_capped: number;
  stake_units: number;
  market_structure_penalty: number;
  cap_active: boolean;
  cap_reasons: string[];
}

export interface EnhancedMarketOpportunityItem {
  market: string;
  selection: string;
  line: number | null;
  pricing: PricingInfo;
  risk: RiskInfo;
  composite_score: number;
  risk_flags: string[];
  skip_reasons: string[];
  confidence: Confidence;
}

export type MatchOddsAvailabilityStatus =
  | "available"
  | "missing_requested_bookmaker"
  | "missing_supported_markets"
  | "missing_all_odds";

export interface MatchOddsAvailability {
  status: MatchOddsAvailabilityStatus;
  requested_bookmaker: BookmakerKey;
  available_bookmakers: string[];
  available_markets: string[];
  message: string;
}

export interface EnhancedMatchAnalysisItem {
  match_id: number;
  kickoff_utc: string;
  competition: CompetitionCode;
  home_team: string;
  away_team: string;
  model_name: string;
  model: MatchModelInfo;
  odds_availability: MatchOddsAvailability;
  opportunities: EnhancedMarketOpportunityItem[];
  skipped_opportunities: EnhancedMarketOpportunityItem[];
  best_bet: EnhancedMarketOpportunityItem | null;
  opportunities_count: number;
}

export interface EnhancedMatchAnalysisResponse {
  matches: EnhancedMatchAnalysisItem[];
  total_opportunities: number;
  total_skipped: number;
  skipped_insufficient_data: number;
  model_name: string;
  xg_fallback_mode: string;
}

/* ---------- Admin / Refresh ---------- */

export interface RefreshRequest {
  competitions: CompetitionCode[];
  season: number;
  markets: MarketKey[];
  refresh_matches: boolean;
  refresh_xg?: boolean;
  refresh_odds: boolean;
  persist_diagnostics?: boolean;
}

export interface RefreshSummaryItem {
  competition: CompetitionCode;
  matches_upserted: number;
  odds_snapshots_inserted: number;
  last_synced_at: string | null;
}

export interface RefreshResponse {
  items: RefreshSummaryItem[];
  refreshed_at: string;
  warnings: string[];
  diagnostics: Record<string, Record<string, number>>;
  diagnostics_version: string;
  diagnostics_summary: Record<string, number>;
  diagnostics_run_id: number | null;
  refresh_health: RefreshHealthSummary;
}

export interface RefreshHealthSummary {
  is_partial: boolean;
  critical_reasons: string[];
  degraded_competitions: CompetitionCode[];
  football_data_payload_incomplete_count: number;
  odds_mapping_miss_count: number;
  odds_rate_limited: boolean;
  odds_events_in_scope: number;
  odds_events_matched: number;
  odds_snapshots_inserted_total: number;
  tolerable_warning_count: number;
}

export type RefreshJobStatus = 'queued' | 'running' | 'succeeded' | 'partial' | 'failed';

export interface RefreshJobCreateResponse {
  job_id: number;
  status: RefreshJobStatus;
  created_at: string;
}

export interface RefreshJobResponse {
  job_id: number;
  status: RefreshJobStatus;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  request: RefreshRequest;
  result: RefreshResponse | null;
  error: string | null;
}

export interface SportmonksBackfillRequest {
  competitions?: CompetitionCode[];
  season_from: number;
  season_to: number;
  incremental?: boolean;
  lookback_days?: number;
  overwrite_existing?: boolean | null;
}

export interface SportmonksBackfillItem {
  competition: CompetitionCode;
  season: number;
  fetch_from: string;
  fetch_to: string;
  rows_received: number;
  raw_rows_upserted: number;
  metric_rows_upserted: number;
  rows_without_xg: number;
  rows_applied: number;
}

export interface SportmonksBackfillResponse {
  started_at: string;
  finished_at: string;
  items: SportmonksBackfillItem[];
  warnings: string[];
  diagnostics: Record<string, Record<string, number>>;
  diagnostics_version: string;
  diagnostics_summary: Record<string, number>;
}

/* ---------- Manual Odds ---------- */

export interface ManualOddsRequest {
  match_id: number;
  bookmaker: BookmakerKey;
  market_key: MarketKey;
  line?: number;
  entries: Array<{
    selection: Selection;
    odds_decimal: number;
  }>;
  // Backward compatibility with legacy OU payload
  odd_over?: number;
  odd_under?: number;
  note?: string;
}

export interface ManualOddsResponse {
  created_rows: number;
  entered_at: string;
}

export interface ManualOddsItem {
  match_id: number;
  bookmaker: BookmakerKey;
  market_key: MarketKey;
  selection: Selection;
  line: number;
  odds_decimal: number;
  entered_at: string;
  note: string | null;
}

export interface ManualOddsListResponse {
  items: ManualOddsItem[];
}

/* ---------- Status ---------- */

export interface SourceStatusItem {
  competition: CompetitionCode;
  football_data_last_sync: string | null;
  odds_api_last_snapshot: string | null;
}

export interface AdminStatusResponse {
  items: SourceStatusItem[];
}

export type VerificationStatus = 'PASS' | 'WARN' | 'FAIL';

export interface AdminDataHealthMarketItem {
  market: MarketKey;
  matches_with_odds: number;
  coverage_pct: number;
  last_snapshot_at: string | null;
}

export interface AdminDataHealthCompetitionItem {
  competition: CompetitionCode;
  season: number;
  matches_total: number;
  finished_matches: number;
  finished_with_xg: number;
  xg_coverage_pct: number;
  upcoming_matches: number;
  upcoming_with_odds: number;
  odds_coverage_pct: number | null;
  stale_scheduled_matches: number;
  health_score: number;
  health_status: VerificationStatus;
  market_coverage: AdminDataHealthMarketItem[];
  last_football_sync: string | null;
  last_odds_snapshot: string | null;
  last_sportmonks_ingest: string | null;
}

export interface AdminDataHealthResponse {
  generated_at: string;
  season: number;
  competitions: CompetitionCode[];
  odds_lookback_hours: number;
  upcoming_window_days: number;
  items: AdminDataHealthCompetitionItem[];
}

export interface AdminDriftBookmakerItem {
  bookmaker: string;
  matches_with_odds: number;
  coverage_pct: number;
}

export interface AdminDriftCompetitionItem {
  competition: CompetitionCode;
  season: number;
  matches_in_window: number;
  matches_with_odds: number;
  previous_matches_with_odds: number;
  delta_matches_with_odds: number;
  delta_pct: number;
  coverage_pct: number;
  bookmaker_coverage: AdminDriftBookmakerItem[];
  status: VerificationStatus;
  reasons: string[];
  competition_payload_degraded: boolean;
  mapping_coverage_low: boolean;
  provider_rate_limited: boolean;
  matches_present_but_no_odds: boolean;
}

export interface AdminRefreshJobsDriftSummary {
  window_hours: number;
  total_jobs: number;
  partial_jobs: number;
  failed_jobs: number;
  partial_ratio: number;
  failed_ratio: number;
}

export interface AdminDriftMonitorResponse {
  generated_at: string;
  season: number;
  competitions: CompetitionCode[];
  window_hours: number;
  refresh_jobs: AdminRefreshJobsDriftSummary;
  items: AdminDriftCompetitionItem[];
}

export interface AdminPipelineVerificationPhase {
  key: string;
  label: string;
  status: VerificationStatus;
  summary: string;
  details: Record<string, unknown>;
  recommendations: string[];
}

export interface AdminPipelineVerificationResponse {
  generated_at: string;
  season: number;
  competitions: CompetitionCode[];
  odds_lookback_hours: number;
  overall_status: VerificationStatus;
  phases: AdminPipelineVerificationPhase[];
}

export interface AdminOpsGateCheck {
  key: string;
  status: VerificationStatus;
  summary: string;
  reasons: string[];
}

export interface AdminOpsGateResponse {
  generated_at: string;
  season: number;
  competitions: CompetitionCode[];
  odds_lookback_hours: number;
  upcoming_window_days: number;
  drift_window_hours: number;
  overall_status: VerificationStatus;
  reasons: string[];
  checks: AdminOpsGateCheck[];
  recommendations: string[];
}

export interface AdminOddsMappingCandidate {
  team_id: number;
  official_name: string;
  score: number;
  match_reason: string;
}

export interface AdminOddsMappingIssue {
  source_team_name: string;
  canonical_name: string;
  occurrences: number;
  not_found_count: number;
  ambiguous_count: number;
  example_leagues: string[];
  candidate_teams: AdminOddsMappingCandidate[];
  recommendation: string | null;
}

export interface AdminOddsMatchLinkFailure {
  event_id: string;
  inferred_competition: CompetitionCode | null;
  league_name: string | null;
  kickoff_utc: string;
  home_team_name: string;
  away_team_name: string;
  home_team_id: number;
  away_team_id: number;
}

export interface AdminOddsMappingDebugResponse {
  generated_at: string;
  season: number;
  competitions: CompetitionCode[];
  window_days: number;
  events_requested: number;
  events_in_scope: number;
  events_out_of_scope: number;
  events_mapping_failed: number;
  events_mapping_ambiguous: number;
  events_match_link_failed: number;
  events_mapped_to_match: number;
  warnings: string[];
  issues: AdminOddsMappingIssue[];
  match_link_failures: AdminOddsMatchLinkFailure[];
}

export interface AdminUnmappedTeamItem {
  source_team_name: string;
  occurrences: number;
  last_seen_at: string;
  mapped_team_id: number | null;
  mapped_team_name: string | null;
}

export interface AdminUnmappedTeamsResponse {
  generated_at: string;
  lookback_days: number;
  items: AdminUnmappedTeamItem[];
}

export type MarketSupportLevel = 'production' | 'experimental';

export interface AdminMarketReadinessGate {
  ready: boolean;
  reason: string;
}

export interface AdminMarketReadiness {
  ingestion: AdminMarketReadinessGate;
  pricing: AdminMarketReadinessGate;
  settlement: AdminMarketReadinessGate;
  all_gates_ready: boolean;
  ready_for_activation: boolean;
  blockers: string[];
  evidence: {
    ingest_runs_with_market_payload: number;
    ingest_runs_with_market_snapshots: number;
    pricing_runs_with_market: number;
    settlement_runs_with_market: number;
    dry_run_reports_with_market: number;
    dry_run_reports_with_candidates: number;
    dry_run_reports_with_settlement_stub: number;
  };
}

export interface AdminMarketCatalogItem {
  key: string;
  label: string;
  group: string;
  support_level: MarketSupportLevel;
  selections: string[];
  requires_line: boolean;
  default_line: number | null;
  configured_enabled: boolean;
  configured_activation_reason: string | null;
  enabled: boolean;
  activation_reason: string | null;
  readiness: AdminMarketReadiness;
}

export interface AdminMarketCatalogResponse {
  generated_at: string;
  experimental_markets_enabled: boolean;
  configured_experimental_markets: string[];
  items: AdminMarketCatalogItem[];
}

export interface TeamMapCreateRequest {
  source: string;
  source_name: string;
  team_id: number;
}

export interface TeamMapResponse {
  id: number;
  source: string;
  source_name: string;
  team_id: number;
}

export interface IngestDiagnosticsCatalogKey {
  key: string;
  label: string;
  description: string;
}

export interface IngestDiagnosticsCatalogResponse {
  diagnostics_version: string;
  stable_summary_keys: IngestDiagnosticsCatalogKey[];
  raw_dynamic_key_patterns: string[];
}

export interface EvaluationReportSummary {
  id: number;
  report_type: string;
  generated_at: string;
  created_at: string;
  window_from: string;
  window_to: string;
  entry_hours_before_kickoff: number;
  competitions: string[];
  matches_considered: number;
  picks: number;
  hit_rate: number;
  roi_pct: number;
  avg_clv_proxy_pct: number;
}

export interface AdminEvaluationReportsResponse {
  items: EvaluationReportSummary[];
}

export interface AdminEvaluationReportsPurgeResponse {
  retention_days: number;
  cutoff_utc: string;
  report_type: string | null;
  dry_run: boolean;
  matched_rows: number;
  deleted_rows: number;
}

export interface AdminEvaluationReportDetailResponse {
  summary: EvaluationReportSummary;
  settlement_skip_reasons: Record<string, number>;
  report: Record<string, unknown>;
}

export interface IngestDiagnosticsRunSummary {
  id: number;
  refreshed_at: string;
  created_at: string;
  diagnostics_version: string;
  season: number;
  competitions: string[];
  markets: string[];
  refresh_matches: boolean;
  refresh_odds: boolean;
  warnings_count: number;
  matches_upserted_total: number;
  odds_snapshots_inserted_total: number;
  odds_discard_total: number;
  odds_rate_limited_runs: number;
}

export interface AdminIngestDiagnosticsRunsResponse {
  items: IngestDiagnosticsRunSummary[];
}

export interface AdminIngestDiagnosticsRunDetailResponse {
  summary: IngestDiagnosticsRunSummary;
  warnings: string[];
  diagnostics_summary: Record<string, number>;
  diagnostics: Record<string, Record<string, number>>;
}

export interface AdminIngestDiagnosticsPurgeResponse {
  retention_days: number;
  cutoff_utc: string;
  diagnostics_version: string | null;
  dry_run: boolean;
  matched_rows: number;
  deleted_rows: number;
}

/* ---------- User Bets / P&L ---------- */

export type BetSettlementStatus = 'won' | 'lost' | 'pending';
export type UserBetListStatus = 'all' | 'pending' | 'settled';

export interface UserBetCreateItem {
  match_id: number;
  home_team: string;
  away_team: string;
  kickoff_utc: string;
  market: string;
  selection: string;
  odds: number;
  fair_odds: number;
  ev_pct: number;
  edge_pct: number;
  confidence: string;
  stake: number;
}

export interface UserBetsCreateRequest {
  confirmation_id: string;
  confirmed_at: string;
  items: UserBetCreateItem[];
}

export interface UserBetsCreateResponse {
  confirmation_id: string;
  created_count: number;
  confirmed_at: string;
}

export interface UserBetOut {
  id: number;
  confirmation_id: string;
  match_id: number;
  home_team: string;
  away_team: string;
  kickoff_utc: string;
  market: string;
  selection: string;
  odds: number;
  fair_odds: number;
  ev_pct: number;
  edge_pct: number;
  confidence: string;
  stake: number;
  confirmed_at: string;
  settled: boolean;
  won: boolean | null;
  home_goals: number | null;
  away_goals: number | null;
  settled_at: string | null;
  profit: number | null;
  skip_reason: string | null;
}

export interface UserBetsListResponse {
  items: UserBetOut[];
  total: number;
}

export interface UserBetsPnLSummary {
  total_bets: number;
  settled_bets: number;
  pending_bets: number;
  wins: number;
  losses: number;
  win_rate: number;
  total_staked: number;
  total_profit: number;
  roi_pct: number;
  best_profit: number;
  worst_loss: number;
}

export interface UserBetsPnLResponse {
  summary: UserBetsPnLSummary;
}
