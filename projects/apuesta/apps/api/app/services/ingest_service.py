from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import logging
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Any

import httpx
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.core.settings import Settings, get_settings
from app.models import (
    Competition,
    Match,
    MatchStatus,
    OddsSnapshot,
    Season,
    SportmonksFixtureRaw,
    SportmonksMetricSnapshot,
    Team,
)
from app.providers.football_data_provider import FootballDataProvider
from app.providers.odds_api_io_provider import OddsApiEvent, OddsApiIOProvider, OddsApiMarketAudit, OddsLine
from app.providers.oddspapi_provider import OddsPapiProvider
from app.providers.sportmonks_provider import SportmonksProvider
from app.providers.the_odds_api_provider import TheOddsApiProvider
from app.providers.understat_provider import UnderstatProvider
from app.schemas import CompetitionCode
from app.services.mapping_service import (
    canonical_fuzzy_match,
    canonical_team_name,
    ensure_team_map,
    resolve_or_create_team,
    resolve_team,
)
from app.services.market_catalog_service import build_market_catalog, collect_market_readiness_evidence


logger = logging.getLogger(__name__)

FOOTBALL_DATA_SOURCE = 'football-data.org'
ODDS_API_SOURCE = 'odds-api.io'
THE_ODDS_API_SOURCE = 'the-odds-api.com'
ODDSPAPI_SOURCE = 'oddspapi.com'
ODDS_SNAPSHOT_SOURCES = (ODDS_API_SOURCE, THE_ODDS_API_SOURCE, ODDSPAPI_SOURCE)
ODDS_SOURCE_PRIORITY = {
    ODDS_API_SOURCE: 3,
    THE_ODDS_API_SOURCE: 2,
    ODDSPAPI_SOURCE: 1,
}
_BASELINE_COVERAGE_WINDOW_HOURS = 24
_MARKET_REQUIRED_SELECTIONS: dict[str, set[str]] = {
    'MATCH_RESULT': {'HOME', 'DRAW', 'AWAY'},
    'BTTS': {'YES', 'NO'},
}
SPORTMONKS_SOURCE = 'sportmonks'

COMPETITION_NAMES: dict[str, str] = {
    'WC': 'FIFA World Cup',
    'PD': 'LaLiga',
    'CL': 'UEFA Champions League',
    'EPL': 'Premier League',
}

DIAGNOSTICS_VERSION = 'v1'
_FOOTBALL_PAYLOAD_ACTIVE_HORIZON_DAYS = 14

DIAGNOSTICS_SUMMARY_CATALOG_V1: tuple[tuple[str, str, str], ...] = (
    ('football_matches_upserted', 'Football matches upserted', 'Football-data matches inserted or updated in current run.'),
    (
        'football_matches_missing_team_names',
        'Football matches missing team names',
        'Football-data rows skipped due to missing home/away team names.',
    ),
    (
        'football_matches_missing_team_names_active_window',
        'Football matches missing team names (active window)',
        'Football-data rows skipped due to missing home/away team names inside the active fixture window.',
    ),
    ('odds_events_received', 'Odds events received', 'Odds-api events fetched for the refresh window.'),
    ('odds_events_in_scope', 'Odds events in scope', 'Odds-api events that passed competition scope checks.'),
    ('odds_events_matched', 'Odds events matched', 'Odds-api events linked to a scheduled internal match.'),
    (
        'odds_team_mapping_not_found',
        'Odds mapping not found',
        'Odds team mapping failures where no candidate team was found.',
    ),
    (
        'odds_team_mapping_ambiguous',
        'Odds mapping ambiguous',
        'Odds team mapping failures where multiple candidate teams were found.',
    ),
    ('odds_snapshots_inserted', 'Odds snapshots inserted', 'Odds snapshot rows inserted in database.'),
    ('odds_discard_total', 'Odds discards total', 'Total semantic discards in odds ingestion pipeline.'),
    ('odds_discard_mapping_failure', 'Discard: mapping failure', 'Events discarded due to team mapping failure.'),
    ('odds_discard_match_link_missing', 'Discard: match link missing', 'Events discarded due to missing scheduled match link.'),
    ('odds_discard_no_odds_payload', 'Discard: no odds payload', 'Events discarded due to empty/unavailable odds payload.'),
    (
        'odds_discard_no_requested_market_lines',
        'Discard: no requested market lines',
        'Events discarded because payload had no requested market lines.',
    ),
    ('odds_rate_limited_runs', 'Odds rate limited runs', 'Refresh runs impacted by odds provider rate limiting.'),
    (
        'odds_market_unavailable',
        'Odds markets unavailable',
        'Odds-api market requests returning unsupported/unavailable market responses.',
    ),
    (
        'odds_bookmaker_empty_payload',
        'Odds bookmaker empty payloads',
        'Odds-api market requests that succeeded but returned no usable bookmaker lines.',
    ),
    (
        'odds_provider_request_failures',
        'Odds provider request failures',
        'Odds-api request or payload failures unrelated to unsupported markets.',
    ),
    (
        'odds_events_partial_insertion',
        'Odds partial event insertions',
        'Matched events where some requested bookmaker/market payloads were empty or unavailable but usable odds were still inserted.',
    ),
    (
        'odds_competitions_polled',
        'Odds competitions polled',
        'Competitions selected by the smart polling planner for the current odds refresh.',
    ),
    (
        'odds_event_budget_applied',
        'Odds event budget applied',
        'Maximum number of matched events the current odds refresh is allowed to process.',
    ),
    (
        'odds_events_deferred_budget',
        'Odds events deferred by budget',
        'Estimated events left for a later cycle because the smart polling budget was reached.',
    ),
    (
        'odds_baseline_matches_targeted',
        'Baseline matches targeted',
        'Upcoming baseline-window matches explicitly prioritized for uniform odds coverage in the current run.',
    ),
    (
        'odds_baseline_matches_zero_bookmakers',
        'Baseline matches with zero bookmakers',
        'Prioritized baseline-window matches that started the run without fresh API coverage for either bookmaker.',
    ),
    (
        'odds_baseline_matches_one_bookmaker',
        'Baseline matches with one bookmaker',
        'Prioritized baseline-window matches that started the run with fresh API coverage for only one bookmaker.',
    ),
    (
        'odds_baseline_matches_stale',
        'Baseline matches stale',
        'Prioritized baseline-window matches that had historical API snapshots but no fresh bookmaker coverage.',
    ),
    (
        'odds_baseline_matches_deferred',
        'Baseline matches deferred',
        'Baseline-window matches left for a later cycle because the event budget was exhausted.',
    ),
    (
        'odds_markets_requested_active',
        'Requested active markets',
        'Requested market keys considered active for current run after market-catalog gating.',
    ),
    (
        'odds_markets_requested_disabled',
        'Requested disabled markets',
        'Requested market keys discarded because they are disabled (typically experimental flag off).',
    ),
    (
        'odds_markets_requested_unknown',
        'Requested unknown markets',
        'Requested market keys discarded because they are unknown to the market catalog.',
    ),
    ('odds_markets_with_payload', 'Distinct markets with payload', 'Distinct markets present in odds provider payload.'),
    ('odds_markets_inserted', 'Distinct markets inserted', 'Distinct markets with at least one inserted snapshot.'),
    (
        'odds_bookmakers_with_payload',
        'Distinct bookmakers with payload',
        'Distinct bookmakers present in odds provider payload.',
    ),
    (
        'odds_bookmakers_inserted',
        'Distinct bookmakers inserted',
        'Distinct bookmakers with at least one inserted snapshot.',
    ),
    ('understat_rows_received', 'Understat rows received', 'Understat xG rows fetched.'),
    ('understat_rows_applied', 'Understat rows applied', 'Understat xG rows applied to internal matches.'),
    ('understat_finished_matches_in_db', 'Understat finished matches in DB', 'Finished matches available for xG matching.'),
    ('understat_team_match_exact', 'Understat team exact match', 'Team names resolved via exact canonical match.'),
    ('understat_team_match_fuzzy', 'Understat team fuzzy match', 'Team names resolved via substring canonical match.'),
    ('understat_team_not_found', 'Understat team not found', 'Team names from Understat with no canonical match.'),
    ('understat_team_ambiguous', 'Understat team ambiguous', 'Team names from Understat matching multiple DB teams.'),
    ('understat_match_not_found', 'Understat match not found', 'Teams resolved but no DB match found within ±1 day.'),
    ('understat_rows_skipped_no_change', 'Understat rows unchanged', 'Understat rows skipped because xG values unchanged.'),
    ('sportmonks_rows_received', 'Sportmonks rows received', 'Sportmonks xG rows fetched.'),
    ('sportmonks_rows_applied', 'Sportmonks rows applied', 'Sportmonks xG rows applied to internal matches.'),
    (
        'sportmonks_rows_without_xg',
        'Sportmonks rows without xG',
        'Sportmonks rows staged without usable home/away xG values.',
    ),
    (
        'sportmonks_raw_rows_upserted',
        'Sportmonks raw rows upserted',
        'Raw Sportmonks fixture staging rows inserted or updated.',
    ),
    (
        'sportmonks_metric_rows_upserted',
        'Sportmonks metric rows upserted',
        'Normalized Sportmonks metric rows inserted or updated.',
    ),
    (
        'sportmonks_finished_matches_in_db',
        'Sportmonks finished matches in DB',
        'Finished matches available for Sportmonks xG matching.',
    ),
    (
        'sportmonks_team_match_exact',
        'Sportmonks team exact match',
        'Team names resolved via exact canonical match for Sportmonks rows.',
    ),
    (
        'sportmonks_team_match_fuzzy',
        'Sportmonks team fuzzy match',
        'Team names resolved via substring canonical match for Sportmonks rows.',
    ),
    (
        'sportmonks_team_not_found',
        'Sportmonks team not found',
        'Team names from Sportmonks with no canonical match.',
    ),
    (
        'sportmonks_team_ambiguous',
        'Sportmonks team ambiguous',
        'Team names from Sportmonks matching multiple DB teams.',
    ),
    (
        'sportmonks_match_not_found',
        'Sportmonks match not found',
        'Teams resolved but no DB match found within ±1 day for Sportmonks rows.',
    ),
    (
        'sportmonks_rows_skipped_no_change',
        'Sportmonks rows unchanged',
        'Sportmonks rows skipped because xG values unchanged.',
    ),
    (
        'sportmonks_rows_skipped_existing',
        'Sportmonks rows skipped existing',
        'Sportmonks rows skipped because xG already existed and overwrite is disabled.',
    ),
)

DIAGNOSTICS_RAW_DYNAMIC_KEY_PATTERNS_V1: tuple[str, ...] = (
    'events_with_market__{market}',
    'events_inserted_market__{market}',
    'odds_snapshots_inserted_market__{market}',
    'events_with_bookmaker__{bookmaker}',
    'events_inserted_bookmaker__{bookmaker}',
    'odds_snapshots_inserted_bookmaker__{bookmaker}',
    'events_competition_hint__{competition}',
    'market_requested__{market}',
    'discard_market_disabled__{market}',
    'discard_market_unknown__{market}',
    'market_unavailable__{market}',
    'bookmaker_empty_payload__{bookmaker}',
    'bookmaker_empty_payload_market__{market}',
    'baseline_missing_bookmaker__{bookmaker}',
    'polling_tier__{tier}',
    'polling_reason__{reason}',
)


@dataclass(slots=True)
class _OddsRefreshEventContext:
    event: OddsApiEvent
    event_source: str
    original_rank: int
    competition_hint: str | None
    home_team: Team | None
    away_team: Team | None
    home_mapping_status: str
    away_mapping_status: str
    match: Match | None
    matched_competition_code: str | None
    baseline_bucket: str | None = None
    missing_recent_bookmakers: tuple[str, ...] = ()


def build_diagnostics_catalog(version: str = DIAGNOSTICS_VERSION) -> dict[str, object]:
    """Build diagnostics metadata catalog for external/admin clients."""
    normalized = (version or '').strip().lower()
    if normalized != DIAGNOSTICS_VERSION:
        raise ValueError(f'Unsupported diagnostics catalog version: {version}')

    stable_summary_keys = [
        {'key': key, 'label': label, 'description': description}
        for key, label, description in DIAGNOSTICS_SUMMARY_CATALOG_V1
    ]
    return {
        'diagnostics_version': DIAGNOSTICS_VERSION,
        'stable_summary_keys': stable_summary_keys,
        'raw_dynamic_key_patterns': list(DIAGNOSTICS_RAW_DYNAMIC_KEY_PATTERNS_V1),
    }


def build_diagnostics_summary(diagnostics: dict[str, dict[str, int]]) -> dict[str, int]:
    """Build stable, versioned summary metrics from raw diagnostics."""
    football = diagnostics.get(FOOTBALL_DATA_SOURCE, {})
    odds = _merge_diagnostics_metrics(diagnostics, ODDS_SNAPSHOT_SOURCES)
    understat = diagnostics.get('understat', {})
    sportmonks = diagnostics.get(SPORTMONKS_SOURCE, {})

    discard_keys = [
        'discard_competition_out_of_scope',
        'discard_mapping_failure',
        'discard_match_link_missing',
        'discard_no_odds_payload',
        'discard_no_requested_market_lines',
        'discard_rate_limited',
        'discard_max_events_reached',
    ]
    odds_discard_total = sum(int(odds.get(key, 0)) for key in discard_keys)

    return {
        'football_matches_upserted': int(football.get('matches_upserted', 0)),
        'football_matches_missing_team_names': int(football.get('matches_missing_team_names', 0)),
        'football_matches_missing_team_names_active_window': int(
            football.get('matches_missing_team_names_active_window', 0)
        ),
        'odds_events_received': int(odds.get('events_received', 0)),
        'odds_events_in_scope': int(odds.get('events_in_scope', 0)),
        'odds_events_matched': int(odds.get('events_matched', 0)),
        'odds_team_mapping_not_found': int(odds.get('team_mapping_not_found', 0)),
        'odds_team_mapping_ambiguous': int(odds.get('team_mapping_ambiguous', 0)),
        'odds_snapshots_inserted': int(odds.get('odds_snapshots_inserted', 0)),
        'odds_discard_total': odds_discard_total,
        'odds_discard_mapping_failure': int(odds.get('discard_mapping_failure', 0)),
        'odds_discard_match_link_missing': int(odds.get('discard_match_link_missing', 0)),
        'odds_discard_no_odds_payload': int(odds.get('discard_no_odds_payload', 0)),
        'odds_discard_no_requested_market_lines': int(odds.get('discard_no_requested_market_lines', 0)),
        'odds_rate_limited_runs': int(odds.get('rate_limited_runs', 0)),
        'odds_market_unavailable': int(odds.get('market_unavailable', 0)),
        'odds_bookmaker_empty_payload': int(odds.get('bookmaker_empty_payload', 0)),
        'odds_provider_request_failures': int(odds.get('provider_request_failure', 0)),
        'odds_events_partial_insertion': int(odds.get('events_partial_insertion', 0)),
        'odds_competitions_polled': int(odds.get('competitions_polled', 0)),
        'odds_event_budget_applied': int(odds.get('event_budget_applied', 0)),
        'odds_events_deferred_budget': int(odds.get('events_deferred_budget', 0)),
        'odds_baseline_matches_targeted': int(odds.get('baseline_matches_targeted', 0)),
        'odds_baseline_matches_zero_bookmakers': int(odds.get('baseline_matches_zero_bookmakers', 0)),
        'odds_baseline_matches_one_bookmaker': int(odds.get('baseline_matches_one_bookmaker', 0)),
        'odds_baseline_matches_stale': int(odds.get('baseline_matches_stale', 0)),
        'odds_baseline_matches_deferred': int(odds.get('baseline_matches_deferred', 0)),
        'odds_markets_requested_active': int(odds.get('markets_requested_active', 0)),
        'odds_markets_requested_disabled': int(odds.get('markets_requested_disabled', 0)),
        'odds_markets_requested_unknown': int(odds.get('markets_requested_unknown', 0)),
        'odds_markets_with_payload': _count_prefixed_metrics(odds, 'events_with_market__'),
        'odds_markets_inserted': _count_prefixed_metrics(odds, 'events_inserted_market__'),
        'odds_bookmakers_with_payload': _count_prefixed_metrics(odds, 'events_with_bookmaker__'),
        'odds_bookmakers_inserted': _count_prefixed_metrics(odds, 'events_inserted_bookmaker__'),
        'understat_rows_received': int(understat.get('rows_received', 0)),
        'understat_rows_applied': int(understat.get('rows_applied', 0)),
        'sportmonks_rows_received': int(sportmonks.get('rows_received', 0)),
        'sportmonks_rows_applied': int(sportmonks.get('rows_applied', 0)),
        'sportmonks_rows_without_xg': int(sportmonks.get('rows_without_xg', 0)),
        'sportmonks_raw_rows_upserted': int(sportmonks.get('raw_rows_upserted', 0)),
        'sportmonks_metric_rows_upserted': int(sportmonks.get('metric_rows_upserted', 0)),
    }


def _merge_diagnostics_metrics(
    diagnostics: dict[str, dict[str, int]],
    sources: tuple[str, ...],
) -> dict[str, int]:
    """Merge diagnostics from multiple sources into one additive metrics map."""
    merged: dict[str, int] = {}
    for source in sources:
        source_metrics = diagnostics.get(source, {})
        for key, value in source_metrics.items():
            merged[key] = merged.get(key, 0) + max(0, int(value))
    return merged


def resolve_requested_market_keys(
    markets: list[str],
    *,
    settings: Settings | None = None,
    readiness_evidence: dict[str, dict[str, int]] | None = None,
) -> tuple[set[str], dict[str, str], set[str]]:
    """Classify requested market keys into active, disabled, and unknown buckets."""
    resolved_settings = settings or get_settings()
    catalog = build_market_catalog(
        settings=resolved_settings,
        include_experimental=True,
        readiness_evidence=readiness_evidence,
    )
    catalog_items = catalog.get('items')
    by_key: dict[str, dict[str, object]] = {}
    if isinstance(catalog_items, list):
        for item in catalog_items:
            if not isinstance(item, dict):
                continue
            key = item.get('key')
            if isinstance(key, str) and key.strip():
                by_key[key.strip().upper()] = item

    active: set[str] = set()
    disabled: dict[str, str] = {}
    unknown: set[str] = set()
    normalized_markets = {market.strip().upper() for market in markets if market and market.strip()}
    for market_key in sorted(normalized_markets):
        item = by_key.get(market_key)
        if item is None:
            unknown.add(market_key)
            continue
        if bool(item.get('enabled')):
            active.add(market_key)
            continue
        reason = item.get('activation_reason')
        disabled[market_key] = str(reason) if isinstance(reason, str) and reason else 'disabled'

    return active, disabled, unknown


class IngestService:
    def __init__(
        self,
        football_provider: FootballDataProvider,
        odds_provider: OddsApiIOProvider,
        odds_fallback_provider: TheOddsApiProvider | None = None,
        odds_secondary_providers: list[tuple[str, TheOddsApiProvider | OddsPapiProvider]] | None = None,
        understat_provider: UnderstatProvider | None = None,
        sportmonks_provider: SportmonksProvider | None = None,
        settings: Settings | None = None,
    ):
        resolved_settings = settings or get_settings()
        self._settings = resolved_settings
        self._football_provider = football_provider
        self._odds_provider = odds_provider
        self._odds_fallback_provider = odds_fallback_provider
        self._odds_secondary_providers: list[tuple[str, TheOddsApiProvider | OddsPapiProvider]] = []
        seen_sources: set[str] = set()
        if odds_fallback_provider is not None:
            self._odds_secondary_providers.append((THE_ODDS_API_SOURCE, odds_fallback_provider))
            seen_sources.add(THE_ODDS_API_SOURCE)
        for source, provider in odds_secondary_providers or []:
            normalized_source = source.strip().lower()
            if not normalized_source or provider is None:
                continue
            if normalized_source in seen_sources:
                continue
            seen_sources.add(normalized_source)
            self._odds_secondary_providers.append((normalized_source, provider))
        if self._odds_secondary_providers and self._odds_fallback_provider is None:
            # Backward-compat alias for old callers that still check this attribute.
            self._odds_fallback_provider = self._odds_secondary_providers[0][1]
        self._understat_provider = understat_provider
        self._sportmonks_provider = sportmonks_provider
        self._odds_api_bookmakers = _parse_csv_tokens(
            str(resolved_settings.ODDS_API_IO_BOOKMAKERS or ''),
            default=['stake'],
        )
        self._odds_api_max_events_per_refresh = max(
            1,
            int(resolved_settings.ODDS_API_IO_MAX_EVENTS_PER_REFRESH),
        )
        self._sportmonks_xg_competitions = {
            code.strip().upper()
            for code in str(resolved_settings.SPORTMONKS_XG_COMPETITIONS or '').split(',')
            if code and code.strip()
        }
        self._sportmonks_xg_overwrite = bool(resolved_settings.SPORTMONKS_XG_OVERWRITE)
        self._sportmonks_incremental_lookback_days = max(
            0,
            int(resolved_settings.SPORTMONKS_INCREMENTAL_LOOKBACK_DAYS),
        )
        self._runtime_warnings: list[str] = []
        self._runtime_diagnostics: dict[str, dict[str, int]] = {}

    def consume_warnings(self) -> list[str]:
        warnings = self._runtime_warnings[:]
        self._runtime_warnings.clear()
        return warnings

    def consume_diagnostics(self) -> dict[str, dict[str, int]]:
        diagnostics: dict[str, dict[str, int]] = {
            source: dict(metrics)
            for source, metrics in self._runtime_diagnostics.items()
        }
        self._runtime_diagnostics.clear()
        return diagnostics

    def _add_warning(self, warning: str) -> None:
        self._runtime_warnings.append(warning)
        logger.warning('%s', warning)

    def _bump_diagnostic(self, source: str, key: str, delta: int = 1) -> None:
        source_key = source.strip().lower()
        metrics = self._runtime_diagnostics.setdefault(source_key, {})
        metrics[key] = metrics.get(key, 0) + max(0, int(delta))

    def _collect_provider_warnings(self) -> None:
        self._runtime_warnings.extend(self._football_provider.consume_warnings())
        self._runtime_warnings.extend(self._odds_provider.consume_warnings())
        for _, secondary_provider in self._odds_secondary_providers:
            self._runtime_warnings.extend(secondary_provider.consume_warnings())
        if self._understat_provider is not None:
            self._runtime_warnings.extend(self._understat_provider.consume_warnings())
        if self._sportmonks_provider is not None:
            self._runtime_warnings.extend(self._sportmonks_provider.consume_warnings())

    def _get_secondary_provider_by_source(self, source: str) -> TheOddsApiProvider | OddsPapiProvider | None:
        target = source.strip().lower()
        for provider_source, provider in self._odds_secondary_providers:
            if provider_source == target:
                return provider
        return None

    def _iter_secondary_providers(self) -> list[tuple[str, TheOddsApiProvider | OddsPapiProvider]]:
        return list(self._odds_secondary_providers)

    def refresh_matches(
        self,
        db: Session,
        competitions: list[str],
        season: int,
        *,
        refresh_xg: bool = True,
    ) -> dict[str, int]:
        counts: dict[str, int] = {code: 0 for code in competitions}
        now_utc = datetime.now(timezone.utc)
        self._bump_diagnostic('football-data.org', 'competitions_requested', len(competitions))

        for code in competitions:
            clean_code = code.upper()
            skipped_missing_team_names = 0
            skipped_missing_team_names_active_window = 0
            competition = self._ensure_competition(db, clean_code)
            season_row = self._ensure_season(db, competition_id=competition.id, season=season)

            try:
                matches = self._football_provider.fetch_matches(clean_code, season)
                self._bump_diagnostic('football-data.org', 'matches_received', len(matches))
            except httpx.RequestError as exc:
                self._add_warning(
                    f'provider=football-data.org code=request_error type={exc.__class__.__name__} scope=matches competition={clean_code} season={season}'
                )
                self._collect_provider_warnings()
                continue
            except httpx.HTTPStatusError as exc:
                status = exc.response.status_code if exc.response is not None else 'n/a'
                self._collect_provider_warnings()
                numeric_status = status if isinstance(status, int) else None
                if numeric_status not in (403, 429) and (numeric_status is None or numeric_status < 500):
                    raise
                self._add_warning(
                    f'provider=football-data.org code=http_{status} scope=matches competition={clean_code} season={season}'
                )
                continue
            if matches:
                competition.name = matches[0].competition_name

            for item in matches:
                if not item.home_team_name or not item.away_team_name:
                    skipped_missing_team_names += 1
                    if item.kickoff_utc <= now_utc + timedelta(days=_FOOTBALL_PAYLOAD_ACTIVE_HORIZON_DAYS):
                        skipped_missing_team_names_active_window += 1
                    continue

                home_team = resolve_or_create_team(
                    db, source='football-data', source_name=item.home_team_name, aliases=item.home_team_aliases,
                )
                away_team = resolve_or_create_team(
                    db, source='football-data', source_name=item.away_team_name, aliases=item.away_team_aliases,
                )

                # Update crest URLs if provided by football-data
                if item.home_crest_url and not home_team.crest_url:
                    home_team.crest_url = item.home_crest_url
                if item.away_crest_url and not away_team.crest_url:
                    away_team.crest_url = item.away_crest_url

                status = _normalize_football_match_status(item.status)

                existing = db.scalar(select(Match).where(Match.external_id == item.external_id).limit(1))
                if existing is None:
                    existing = Match(
                        external_id=item.external_id, competition_id=competition.id, season_id=season_row.id,
                        kickoff_utc=item.kickoff_utc, status=status, matchday=item.matchday,
                        home_team_id=home_team.id, away_team_id=away_team.id,
                        source=FOOTBALL_DATA_SOURCE, last_synced_at=now_utc,
                    )
                    db.add(existing)
                else:
                    existing.competition_id = competition.id
                    existing.season_id = season_row.id
                    existing.kickoff_utc = item.kickoff_utc
                    existing.status = status
                    existing.matchday = item.matchday
                    existing.home_team_id = home_team.id
                    existing.away_team_id = away_team.id
                    existing.source = FOOTBALL_DATA_SOURCE
                    existing.last_synced_at = now_utc

                if status == MatchStatus.FINISHED:
                    existing.home_goals = item.home_goals
                    existing.away_goals = item.away_goals

                counts[clean_code] += 1
                self._bump_diagnostic('football-data.org', 'matches_upserted')

            if (
                refresh_xg
                and self._understat_provider is not None
                and clean_code in self._understat_provider.supported_competitions
            ):
                updated_xg = self._refresh_understat_xg(
                    db,
                    competition_code=clean_code,
                    competition_id=competition.id,
                    season_id=season_row.id,
                    season=season,
                )
                if updated_xg:
                    logger.info('understat_xg_updated competition=%s season=%s updated=%s', clean_code, season, updated_xg)
            if refresh_xg and self._sportmonks_provider is not None and clean_code in self._sportmonks_xg_competitions:
                sportmonks_updated_xg = self._refresh_sportmonks_xg(
                    db,
                    competition_code=clean_code,
                    competition_id=competition.id,
                    season_id=season_row.id,
                    season=season,
                    overwrite_existing=self._sportmonks_xg_overwrite,
                    incremental=True,
                    incremental_lookback_days=self._sportmonks_incremental_lookback_days,
                )
                if sportmonks_updated_xg:
                    logger.info(
                        'sportmonks_xg_updated competition=%s season=%s updated=%s',
                        clean_code,
                        season,
                        sportmonks_updated_xg,
                    )

            if skipped_missing_team_names:
                self._add_warning(
                    'provider=football-data.org code=payload_incomplete '
                    f'scope=matches competition={clean_code} season={season} '
                    f'missing_team_names={skipped_missing_team_names} '
                    f'active_window_missing_team_names={skipped_missing_team_names_active_window}'
                )
                self._bump_diagnostic('football-data.org', 'matches_missing_team_names', skipped_missing_team_names)
                if skipped_missing_team_names_active_window:
                    self._bump_diagnostic(
                        'football-data.org',
                        'matches_missing_team_names_active_window',
                        skipped_missing_team_names_active_window,
                    )

            self._collect_provider_warnings()

        db.commit()
        self._collect_provider_warnings()
        logger.info('refresh_matches completed counts=%s', counts)
        return counts

    def _ensure_competition(self, db: Session, code: str) -> Competition:
        """Idempotent competition lookup/create safe under concurrent refresh calls."""
        clean_code = code.strip().upper()
        if not clean_code:
            raise RuntimeError('Competition code is required.')

        db.execute(
            pg_insert(Competition)
            .values(code=clean_code, name=COMPETITION_NAMES.get(clean_code, clean_code))
            .on_conflict_do_nothing(index_elements=[Competition.code])
        )

        competition = db.scalar(select(Competition).where(Competition.code == clean_code).limit(1))
        if competition is None:  # pragma: no cover
            raise RuntimeError(f'Failed to resolve competition row for {clean_code}.')
        return competition

    def _ensure_season(self, db: Session, *, competition_id: int, season: int) -> Season:
        """Idempotent season lookup/create safe under concurrent refresh calls."""
        db.execute(
            pg_insert(Season)
            .values(
                competition_id=competition_id,
                year_start=season,
                year_end=season + 1,
            )
            .on_conflict_do_nothing(
                constraint='uq_season_comp_year_start',
            )
        )

        season_row = db.scalar(
            select(Season)
            .where(Season.competition_id == competition_id, Season.year_start == season)
            .limit(1)
        )
        if season_row is None:  # pragma: no cover
            raise RuntimeError(
                f'Failed to resolve season row for competition_id={competition_id} season={season}.'
            )
        return season_row

    @staticmethod
    def _resolve_canonical_team_ids(
        canonical: str, canonical_to_team_ids: dict[str, set[int]],
    ) -> tuple[set[int], str]:
        """Resolve a canonical team name to team IDs.

        Returns (team_ids, match_type) where match_type is 'exact', 'fuzzy',
        'ambiguous', or 'not_found'.
        """
        exact = canonical_to_team_ids.get(canonical)
        if exact and len(exact) == 1:
            return exact, 'exact'
        if exact and len(exact) > 1:
            return exact, 'ambiguous'

        # Substring match (same logic as resolve_team in mapping_service)
        candidates: set[int] = set()
        for team_canonical, ids in canonical_to_team_ids.items():
            if canonical_fuzzy_match(canonical, team_canonical):
                candidates.update(ids)

        if len(candidates) == 1:
            return candidates, 'fuzzy'
        if len(candidates) > 1:
            return candidates, 'ambiguous'
        return set(), 'not_found'

    def backfill_sportmonks_xg(
        self,
        db: Session,
        *,
        competitions: list[str],
        season_from: int,
        season_to: int,
        incremental: bool,
        lookback_days: int | None = None,
        overwrite_existing: bool | None = None,
    ) -> list[dict[str, Any]]:
        if self._sportmonks_provider is None:
            raise RuntimeError('Sportmonks provider is not enabled.')
        if season_from > season_to:
            raise RuntimeError('season_from must be <= season_to.')

        ordered_competitions: list[str] = []
        seen: set[str] = set()
        for code in competitions:
            clean = str(code or '').strip().upper()
            if not clean or clean in seen:
                continue
            seen.add(clean)
            ordered_competitions.append(clean)
        if not ordered_competitions:
            raise RuntimeError('At least one competition is required.')

        resolved_overwrite = self._sportmonks_xg_overwrite if overwrite_existing is None else bool(overwrite_existing)
        resolved_lookback_days = (
            self._sportmonks_incremental_lookback_days
            if lookback_days is None
            else max(0, int(lookback_days))
        )

        results: list[dict[str, Any]] = []
        for season in range(season_from, season_to + 1):
            for competition_code in ordered_competitions:
                competition = self._ensure_competition(db, competition_code)
                season_row = self._ensure_season(db, competition_id=competition.id, season=season)
                details: dict[str, Any] = {}
                rows_applied = self._refresh_sportmonks_xg(
                    db,
                    competition_code=competition_code,
                    competition_id=competition.id,
                    season_id=season_row.id,
                    season=season,
                    overwrite_existing=resolved_overwrite,
                    incremental=incremental,
                    incremental_lookback_days=resolved_lookback_days,
                    details=details,
                )
                results.append(
                    {
                        'competition_code': competition_code,
                        'season': season,
                        'fetch_from': details.get('fetch_from'),
                        'fetch_to': details.get('fetch_to'),
                        'rows_received': int(details.get('rows_received', 0)),
                        'raw_rows_upserted': int(details.get('raw_rows_upserted', 0)),
                        'metric_rows_upserted': int(details.get('metric_rows_upserted', 0)),
                        'rows_without_xg': int(details.get('rows_without_xg', 0)),
                        'rows_applied': int(rows_applied),
                    }
                )

        db.commit()
        self._collect_provider_warnings()
        return results

    def _refresh_understat_xg(
        self,
        db: Session,
        *,
        competition_code: str,
        competition_id: int,
        season_id: int,
        season: int,
    ) -> int:
        if self._understat_provider is None:
            return 0

        try:
            source_rows = self._understat_provider.fetch_match_xg(competition_code=competition_code, season=season)
            self._bump_diagnostic('understat', 'rows_received', len(source_rows))
        except Exception as exc:  # pragma: no cover
            self._add_warning(
                f'provider=understat code=request_error type={exc.__class__.__name__} '
                f'scope=match_xg competition={competition_code} season={season}'
            )
            self._collect_provider_warnings()
            return 0

        if not source_rows:
            return 0

        matches = list(
            db.scalars(
                select(Match).where(
                    Match.competition_id == competition_id,
                    Match.season_id == season_id,
                    Match.status == MatchStatus.FINISHED,
                )
            ).all()
        )
        self._bump_diagnostic('understat', 'finished_matches_in_db', len(matches))
        if not matches:
            self._add_warning(
                f'provider=understat code=no_finished_matches scope=match_xg '
                f'competition={competition_code} season={season}'
            )
            return 0

        team_ids = {m.home_team_id for m in matches} | {m.away_team_id for m in matches}
        teams = list(db.scalars(select(Team).where(Team.id.in_(team_ids))).all())

        canonical_to_team_ids: dict[str, set[int]] = defaultdict(set)
        for team in teams:
            names = [team.official_name, *team.aliases]
            for raw_name in names:
                norm = canonical_team_name(raw_name)
                if norm:
                    canonical_to_team_ids[norm].add(team.id)

        match_index: dict[tuple[int, int, date], Match] = {}
        for match in matches:
            match_index[(match.home_team_id, match.away_team_id, match.kickoff_utc.date())] = match

        updated = 0
        teams_not_found: list[str] = []
        teams_ambiguous: list[str] = []

        for row in source_rows:
            home_norm = canonical_team_name(row.home_team_name)
            away_norm = canonical_team_name(row.away_team_name)

            home_ids, home_match_type = self._resolve_canonical_team_ids(home_norm, canonical_to_team_ids)
            away_ids, away_match_type = self._resolve_canonical_team_ids(away_norm, canonical_to_team_ids)

            # Track match type diagnostics
            if home_match_type == 'exact':
                self._bump_diagnostic('understat', 'team_match_exact')
            elif home_match_type == 'fuzzy':
                self._bump_diagnostic('understat', 'team_match_fuzzy')
            elif home_match_type == 'not_found':
                self._bump_diagnostic('understat', 'team_not_found')
                if row.home_team_name not in teams_not_found:
                    teams_not_found.append(row.home_team_name)
            elif home_match_type == 'ambiguous':
                self._bump_diagnostic('understat', 'team_ambiguous')
                if row.home_team_name not in teams_ambiguous:
                    teams_ambiguous.append(row.home_team_name)

            if away_match_type == 'exact':
                self._bump_diagnostic('understat', 'team_match_exact')
            elif away_match_type == 'fuzzy':
                self._bump_diagnostic('understat', 'team_match_fuzzy')
            elif away_match_type == 'not_found':
                self._bump_diagnostic('understat', 'team_not_found')
                if row.away_team_name not in teams_not_found:
                    teams_not_found.append(row.away_team_name)
            elif away_match_type == 'ambiguous':
                self._bump_diagnostic('understat', 'team_ambiguous')
                if row.away_team_name not in teams_ambiguous:
                    teams_ambiguous.append(row.away_team_name)

            if len(home_ids) != 1 or len(away_ids) != 1:
                continue

            home_id = next(iter(home_ids))
            away_id = next(iter(away_ids))
            row_date = row.kickoff_utc.date()

            match = (
                match_index.get((home_id, away_id, row_date))
                or match_index.get((home_id, away_id, row_date - timedelta(days=1)))
                or match_index.get((home_id, away_id, row_date + timedelta(days=1)))
            )
            if match is None:
                self._bump_diagnostic('understat', 'match_not_found')
                continue

            new_home_xg = float(row.home_xg)
            new_away_xg = float(row.away_xg)
            changed = (match.home_xg is None or abs(float(match.home_xg) - new_home_xg) > 1e-6) or (
                match.away_xg is None or abs(float(match.away_xg) - new_away_xg) > 1e-6
            )
            if not changed:
                self._bump_diagnostic('understat', 'rows_skipped_no_change')
                continue

            match.home_xg = new_home_xg
            match.away_xg = new_away_xg
            updated += 1

        if updated:
            self._bump_diagnostic('understat', 'rows_applied', updated)

        if teams_not_found:
            self._add_warning(
                f'provider=understat code=team_not_found scope=match_xg season={season} '
                f'teams={",".join(teams_not_found)}'
            )
        if teams_ambiguous:
            self._add_warning(
                f'provider=understat code=team_ambiguous scope=match_xg season={season} '
                f'teams={",".join(teams_ambiguous)}'
            )

        return updated

    def _refresh_sportmonks_xg(
        self,
        db: Session,
        *,
        competition_code: str,
        competition_id: int,
        season_id: int,
        season: int,
        overwrite_existing: bool,
        incremental: bool,
        incremental_lookback_days: int,
        details: dict[str, Any] | None = None,
    ) -> int:
        if self._sportmonks_provider is None:
            return 0

        fetch_from, fetch_to = self._resolve_sportmonks_fetch_window(
            db,
            competition_code=competition_code,
            season=season,
            incremental=incremental,
            incremental_lookback_days=incremental_lookback_days,
        )

        try:
            source_rows = self._sportmonks_provider.fetch_match_xg(
                competition_code=competition_code,
                season=season,
                include_without_xg=True,
                date_from=fetch_from,
                date_to=fetch_to,
            )
            self._bump_diagnostic(SPORTMONKS_SOURCE, 'rows_received', len(source_rows))
        except Exception as exc:  # pragma: no cover
            self._add_warning(
                f'provider=sportmonks code=request_error type={exc.__class__.__name__} '
                f'scope=match_xg competition={competition_code} season={season}'
            )
            self._collect_provider_warnings()
            if details is not None:
                details.update(
                    {
                        'fetch_from': fetch_from,
                        'fetch_to': fetch_to,
                        'rows_received': 0,
                        'raw_rows_upserted': 0,
                        'metric_rows_upserted': 0,
                        'rows_without_xg': 0,
                    }
                )
            return 0

        rows_received = len(source_rows)
        raw_rows_upserted = 0
        metric_rows_upserted = 0
        rows_without_xg = 0
        if not source_rows:
            if details is not None:
                details.update(
                    {
                        'fetch_from': fetch_from,
                        'fetch_to': fetch_to,
                        'rows_received': rows_received,
                        'raw_rows_upserted': raw_rows_upserted,
                        'metric_rows_upserted': metric_rows_upserted,
                        'rows_without_xg': rows_without_xg,
                    }
                )
            return 0

        rows_with_xg: list[Any] = []
        for row in source_rows:
            metric_count = self._stage_sportmonks_fixture_row(
                db,
                competition_code=competition_code,
                season=season,
                row=row,
            )
            self._bump_diagnostic(SPORTMONKS_SOURCE, 'raw_rows_upserted')
            raw_rows_upserted += 1
            if metric_count > 0:
                self._bump_diagnostic(SPORTMONKS_SOURCE, 'metric_rows_upserted', metric_count)
                metric_rows_upserted += metric_count
            if row.home_xg is None or row.away_xg is None:
                self._bump_diagnostic(SPORTMONKS_SOURCE, 'rows_without_xg')
                rows_without_xg += 1
                continue
            rows_with_xg.append(row)

        matches = list(
            db.scalars(
                select(Match).where(
                    Match.competition_id == competition_id,
                    Match.season_id == season_id,
                    Match.status == MatchStatus.FINISHED,
                )
            ).all()
        )
        self._bump_diagnostic(SPORTMONKS_SOURCE, 'finished_matches_in_db', len(matches))
        if not matches:
            self._add_warning(
                f'provider=sportmonks code=no_finished_matches scope=match_xg '
                f'competition={competition_code} season={season}'
            )
            if details is not None:
                details.update(
                    {
                        'fetch_from': fetch_from,
                        'fetch_to': fetch_to,
                        'rows_received': rows_received,
                        'raw_rows_upserted': raw_rows_upserted,
                        'metric_rows_upserted': metric_rows_upserted,
                        'rows_without_xg': rows_without_xg,
                    }
                )
            return 0

        team_ids = {m.home_team_id for m in matches} | {m.away_team_id for m in matches}
        teams = list(db.scalars(select(Team).where(Team.id.in_(team_ids))).all())

        canonical_to_team_ids: dict[str, set[int]] = defaultdict(set)
        for team in teams:
            names = [team.official_name, *team.aliases]
            for raw_name in names:
                norm = canonical_team_name(raw_name)
                if norm:
                    canonical_to_team_ids[norm].add(team.id)

        match_index: dict[tuple[int, int, date], Match] = {}
        for match in matches:
            match_index[(match.home_team_id, match.away_team_id, match.kickoff_utc.date())] = match

        updated = 0
        teams_not_found: list[str] = []
        teams_ambiguous: list[str] = []

        for row in rows_with_xg:
            home_norm = canonical_team_name(row.home_team_name)
            away_norm = canonical_team_name(row.away_team_name)

            home_ids, home_match_type = self._resolve_canonical_team_ids(home_norm, canonical_to_team_ids)
            away_ids, away_match_type = self._resolve_canonical_team_ids(away_norm, canonical_to_team_ids)

            if home_match_type == 'exact':
                self._bump_diagnostic(SPORTMONKS_SOURCE, 'team_match_exact')
            elif home_match_type == 'fuzzy':
                self._bump_diagnostic(SPORTMONKS_SOURCE, 'team_match_fuzzy')
            elif home_match_type == 'not_found':
                self._bump_diagnostic(SPORTMONKS_SOURCE, 'team_not_found')
                if row.home_team_name not in teams_not_found:
                    teams_not_found.append(row.home_team_name)
            elif home_match_type == 'ambiguous':
                self._bump_diagnostic(SPORTMONKS_SOURCE, 'team_ambiguous')
                if row.home_team_name not in teams_ambiguous:
                    teams_ambiguous.append(row.home_team_name)

            if away_match_type == 'exact':
                self._bump_diagnostic(SPORTMONKS_SOURCE, 'team_match_exact')
            elif away_match_type == 'fuzzy':
                self._bump_diagnostic(SPORTMONKS_SOURCE, 'team_match_fuzzy')
            elif away_match_type == 'not_found':
                self._bump_diagnostic(SPORTMONKS_SOURCE, 'team_not_found')
                if row.away_team_name not in teams_not_found:
                    teams_not_found.append(row.away_team_name)
            elif away_match_type == 'ambiguous':
                self._bump_diagnostic(SPORTMONKS_SOURCE, 'team_ambiguous')
                if row.away_team_name not in teams_ambiguous:
                    teams_ambiguous.append(row.away_team_name)

            if len(home_ids) != 1 or len(away_ids) != 1:
                continue

            home_id = next(iter(home_ids))
            away_id = next(iter(away_ids))
            row_date = row.kickoff_utc.date()

            match = (
                match_index.get((home_id, away_id, row_date))
                or match_index.get((home_id, away_id, row_date - timedelta(days=1)))
                or match_index.get((home_id, away_id, row_date + timedelta(days=1)))
            )
            if match is None:
                self._bump_diagnostic(SPORTMONKS_SOURCE, 'match_not_found')
                continue

            if not overwrite_existing and match.home_xg is not None and match.away_xg is not None:
                self._bump_diagnostic(SPORTMONKS_SOURCE, 'rows_skipped_existing')
                continue

            new_home_xg = float(row.home_xg)
            new_away_xg = float(row.away_xg)
            changed = (match.home_xg is None or abs(float(match.home_xg) - new_home_xg) > 1e-6) or (
                match.away_xg is None or abs(float(match.away_xg) - new_away_xg) > 1e-6
            )
            if not changed:
                self._bump_diagnostic(SPORTMONKS_SOURCE, 'rows_skipped_no_change')
                continue

            match.home_xg = new_home_xg
            match.away_xg = new_away_xg
            updated += 1

        if updated:
            self._bump_diagnostic(SPORTMONKS_SOURCE, 'rows_applied', updated)

        if teams_not_found:
            self._add_warning(
                f'provider=sportmonks code=team_not_found scope=match_xg '
                f'competition={competition_code} season={season} teams={",".join(teams_not_found)}'
            )
        if teams_ambiguous:
            self._add_warning(
                f'provider=sportmonks code=team_ambiguous scope=match_xg '
                f'competition={competition_code} season={season} teams={",".join(teams_ambiguous)}'
            )

        if details is not None:
            details.update(
                {
                    'fetch_from': fetch_from,
                    'fetch_to': fetch_to,
                    'rows_received': rows_received,
                    'raw_rows_upserted': raw_rows_upserted,
                    'metric_rows_upserted': metric_rows_upserted,
                    'rows_without_xg': rows_without_xg,
                }
            )
        return updated

    def _resolve_sportmonks_fetch_window(
        self,
        db: Session,
        *,
        competition_code: str,
        season: int,
        incremental: bool,
        incremental_lookback_days: int,
    ) -> tuple[date, date]:
        season_start = date(season, 7, 1)
        season_end = date(season + 1, 7, 15)
        if not incremental:
            return season_start, season_end

        max_kickoff = db.scalar(
            select(func.max(SportmonksFixtureRaw.kickoff_utc)).where(
                SportmonksFixtureRaw.competition_code == competition_code,
                SportmonksFixtureRaw.season_year == season,
            )
        )
        if max_kickoff is None:
            return season_start, season_end

        lookback = max(0, int(incremental_lookback_days))
        start = max_kickoff.date() - timedelta(days=lookback)
        if start < season_start:
            start = season_start
        if start > season_end:
            start = season_end
        return start, season_end

    def _stage_sportmonks_fixture_row(
        self,
        db: Session,
        *,
        competition_code: str,
        season: int,
        row: Any,
    ) -> int:
        payload = _build_sportmonks_raw_payload(
            row=row,
            competition_code=competition_code,
            season=season,
        )
        payload_hash = _stable_payload_hash(payload)

        fixture_stmt = (
            pg_insert(SportmonksFixtureRaw)
            .values(
                provider_fixture_id=row.provider_fixture_id,
                competition_code=competition_code,
                season_year=season,
                kickoff_utc=row.kickoff_utc,
                home_team_name=row.home_team_name,
                away_team_name=row.away_team_name,
                home_xg=_coerce_metric_float(getattr(row, 'home_xg', None)),
                away_xg=_coerce_metric_float(getattr(row, 'away_xg', None)),
                raw_payload=payload,
                payload_hash=payload_hash,
                source=SPORTMONKS_SOURCE,
            )
            .on_conflict_do_update(
                index_elements=['provider_fixture_id', 'payload_hash'],
                index_where=SportmonksFixtureRaw.provider_fixture_id.isnot(None),
                set_={
                    'competition_code': competition_code,
                    'season_year': season,
                    'kickoff_utc': row.kickoff_utc,
                    'home_team_name': row.home_team_name,
                    'away_team_name': row.away_team_name,
                    'home_xg': _coerce_metric_float(getattr(row, 'home_xg', None)),
                    'away_xg': _coerce_metric_float(getattr(row, 'away_xg', None)),
                    'raw_payload': payload,
                    'source': SPORTMONKS_SOURCE,
                    'ingested_at': func.now(),
                },
            )
            .returning(SportmonksFixtureRaw.id)
        )
        fixture_raw_id = db.execute(fixture_stmt).scalar_one()

        metric_rows = _normalize_sportmonks_metric_rows(row)
        metric_rows_upserted = 0
        for metric in metric_rows:
            metric_stmt = (
                pg_insert(SportmonksMetricSnapshot)
                .values(
                    fixture_raw_id=fixture_raw_id,
                    provider_fixture_id=row.provider_fixture_id,
                    competition_code=competition_code,
                    season_year=season,
                    metric_key=metric['metric_key'],
                    side=metric.get('side') or '',
                    period_key=metric.get('period_key') or '',
                    participant_scope=metric.get('participant_scope'),
                    participant_name=metric.get('participant_name') or '',
                    metric_value=metric.get('metric_value'),
                    source_path=metric.get('source_path'),
                )
                .on_conflict_do_update(
                    constraint='uq_sportmonks_metric_snapshot_unique',
                    set_={
                        'provider_fixture_id': row.provider_fixture_id,
                        'competition_code': competition_code,
                        'season_year': season,
                        'participant_scope': metric.get('participant_scope'),
                        'metric_value': metric.get('metric_value'),
                        'source_path': metric.get('source_path'),
                        'ingested_at': func.now(),
                    },
                )
            )
            db.execute(metric_stmt)
            metric_rows_upserted += 1

        return metric_rows_upserted

    def refresh_odds_stake(
        self,
        db: Session,
        *,
        competitions: list[str],
        markets: list[str],
        window_days: int,
        max_events_override: int | None = None,
        competition_priority: dict[str, int] | None = None,
        polling_tier: str | None = None,
        polling_reason: str | None = None,
        events_deferred_budget: int = 0,
    ) -> dict[str, int]:
        """Refresh odds for ALL markets (OU 1.5/2.5/3.5, 1X2, BTTS) from odds-api.io.

        Stops early if the provider reports a rate-limit (HTTP 429) and commits
        whatever data was gathered up to that point.
        """
        counts: dict[str, int] = {code: 0 for code in competitions}
        competition_priority = {
            str(code).strip().upper(): int(rank)
            for code, rank in (competition_priority or {}).items()
            if str(code).strip()
        }
        max_events_limit = max(
            1,
            int(max_events_override if max_events_override is not None else self._odds_api_max_events_per_refresh),
        )
        self._bump_diagnostic('odds-api.io', 'competitions_requested', len(competitions))
        self._bump_diagnostic('odds-api.io', 'competitions_polled', len(competition_priority) or len(competitions))
        self._bump_diagnostic('odds-api.io', 'markets_requested', len(markets))
        self._bump_diagnostic(
            'odds-api.io',
            'max_events_per_refresh',
            max_events_limit,
        )
        self._bump_diagnostic('odds-api.io', 'event_budget_applied', max_events_limit)
        if events_deferred_budget > 0:
            self._bump_diagnostic('odds-api.io', 'events_deferred_budget', max(0, int(events_deferred_budget)))
        if polling_tier:
            self._bump_diagnostic('odds-api.io', f'polling_tier__{_diag_segment(polling_tier)}')
        if polling_reason:
            self._bump_diagnostic('odds-api.io', f'polling_reason__{_diag_segment(polling_reason)}')
        self._bump_diagnostic('odds-api.io', 'bookmakers_requested', len(self._odds_api_bookmakers))
        for bookmaker in self._odds_api_bookmakers:
            self._bump_diagnostic('odds-api.io', f'bookmaker_requested__{_diag_segment(bookmaker)}')
        requested_market_keys = {market.strip().upper() for market in markets if market and market.strip()}
        for market in sorted(requested_market_keys):
            self._bump_diagnostic('odds-api.io', f'market_requested__{_diag_segment(market)}')
        active_market_keys, disabled_market_keys, unknown_market_keys = resolve_requested_market_keys(
            list(requested_market_keys),
            readiness_evidence=collect_market_readiness_evidence(db),
        )
        self._bump_diagnostic('odds-api.io', 'markets_requested_active', len(active_market_keys))
        if disabled_market_keys:
            self._bump_diagnostic('odds-api.io', 'markets_requested_disabled', len(disabled_market_keys))
            for market, reason in sorted(disabled_market_keys.items()):
                self._bump_diagnostic('odds-api.io', f'discard_market_disabled__{_diag_segment(market)}')
                self._add_warning(
                    f'provider=odds-api.io code=market_disabled scope=requested_markets market={market} reason={reason}'
                )
        if unknown_market_keys:
            self._bump_diagnostic('odds-api.io', 'markets_requested_unknown', len(unknown_market_keys))
            for market in sorted(unknown_market_keys):
                self._bump_diagnostic('odds-api.io', f'discard_market_unknown__{_diag_segment(market)}')
                self._add_warning(
                    f'provider=odds-api.io code=market_unknown scope=requested_markets market={market}'
                )
        requested_market_keys = active_market_keys
        if not requested_market_keys:
            self._add_warning('provider=odds-api.io code=no_active_market_requested scope=requested_markets')
            self._collect_provider_warnings()
            return counts

        def _consume_market_audits(
            provider: OddsApiIOProvider | TheOddsApiProvider | OddsPapiProvider,
            *,
            source: str,
            market_unavailable_by_source: dict[str, set[str]],
            bookmaker_empty_by_source: dict[str, set[str]],
            request_failures_by_source: dict[str, set[str]],
        ) -> None:
            consume = getattr(provider, 'consume_market_audits', None)
            if not callable(consume):
                return
            audits = consume()
            for audit in audits:
                if not isinstance(audit, OddsApiMarketAudit):
                    continue
                market_key = _diag_segment(audit.market)
                bookmaker_key = _diag_segment(audit.bookmaker)
                if audit.status == 'unavailable_market':
                    self._bump_diagnostic(source, 'market_unavailable')
                    self._bump_diagnostic(source, f'market_unavailable__{market_key}')
                    market_unavailable_by_source[source].add(audit.market)
                elif audit.status == 'available_but_empty':
                    self._bump_diagnostic(source, 'bookmaker_empty_payload')
                    self._bump_diagnostic(source, f'bookmaker_empty_payload__{bookmaker_key}')
                    self._bump_diagnostic(source, f'bookmaker_empty_payload_market__{market_key}')
                    bookmaker_empty_by_source[source].add(audit.bookmaker)
                elif audit.status in {'request_failed', 'payload_error'}:
                    self._bump_diagnostic(source, 'provider_request_failure')
                    request_failures_by_source[source].add(audit.market)

        # Reset rate-limit flags from previous refresh.
        self._odds_provider.rate_limited = False
        for _, secondary_provider in self._iter_secondary_providers():
            secondary_provider.rate_limited = False

        competition_set = {code.upper() for code in competitions}
        now_utc = datetime.now(timezone.utc)
        window_to = now_utc + timedelta(days=window_days)
        events: list[OddsApiEvent] = []
        event_source_by_id: dict[str, str] = {}
        secondary_event_lookup_by_source: dict[str, dict[tuple[str, str, str], list[OddsApiEvent]]] = {}
        try:
            events = self._odds_provider.fetch_events(
                sport='football',
                date_from=now_utc,
                date_to=window_to,
                limit=1000,
            )
            self._bump_diagnostic(ODDS_API_SOURCE, 'events_received', len(events))
            for event in events:
                event_source_by_id[event.event_id] = ODDS_API_SOURCE
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code if exc.response is not None else 'n/a'
            self._add_warning(f'provider={ODDS_API_SOURCE} code=http_{status} scope=events')
        except httpx.RequestError as exc:
            self._add_warning(f'provider={ODDS_API_SOURCE} code=request_error type={exc.__class__.__name__} scope=events')

        if self._odds_provider.rate_limited:
            self._add_warning(f'provider={ODDS_API_SOURCE} code=http_429 scope=events')

        # Fetch events from secondary providers and merge non-duplicate events.
        existing_event_lookup = _build_fallback_event_lookup(events)
        for secondary_source, secondary_provider in self._iter_secondary_providers():
            try:
                secondary_events = secondary_provider.fetch_events(
                    sport='football',
                    date_from=now_utc,
                    date_to=window_to,
                    limit=1000,
                    competitions=competition_set,
                )
                self._bump_diagnostic(secondary_source, 'events_received', len(secondary_events))
                secondary_event_lookup_by_source[secondary_source] = _build_fallback_event_lookup(secondary_events)
                for ev in secondary_events:
                    if ev.event_id not in event_source_by_id:
                        if _find_fallback_event(
                            primary_event=ev,
                            fallback_lookup=existing_event_lookup,
                        ) is not None:
                            continue
                        events.append(ev)
                        event_source_by_id[ev.event_id] = secondary_source
                        existing_event_lookup = _build_fallback_event_lookup(events)
            except httpx.HTTPStatusError as exc:
                status = exc.response.status_code if exc.response is not None else 'n/a'
                self._add_warning(f'provider={secondary_source} code=http_{status} scope=events')
            except httpx.RequestError as exc:
                self._add_warning(
                    f'provider={secondary_source} code=request_error type={exc.__class__.__name__} scope=events'
                )

        if not events:
            self._collect_provider_warnings()
            return counts

        def _event_sort_key(event: OddsApiEvent) -> tuple[int, int, datetime]:
            competition_hint = _infer_competition_code(event)
            competition_rank = competition_priority.get(competition_hint or '', len(competitions) + 1)
            kickoff_utc = event.kickoff_utc.astimezone(timezone.utc)
            hours_to_kickoff = max(0.0, (kickoff_utc - now_utc).total_seconds() / 3600.0)
            hot_threshold = max(1, int(self._settings.SMART_ODDS_POLLING_HOT_WINDOW_HOURS))
            warm_threshold = max(hot_threshold, int(self._settings.SMART_ODDS_POLLING_WARM_WINDOW_HOURS))
            window_rank = 0 if hours_to_kickoff <= hot_threshold else 1 if hours_to_kickoff <= warm_threshold else 2
            return (competition_rank, window_rank, kickoff_utc)

        events.sort(key=_event_sort_key)

        # Preload all teams once to avoid O(n) full-table scan per resolve_team call
        all_teams = list(db.scalars(select(Team)).all())
        event_contexts: list[_OddsRefreshEventContext] = []

        for index, event in enumerate(events):
            event_source = event_source_by_id.get(event.event_id, ODDS_API_SOURCE)
            competition_hint = _infer_competition_code(event)
            home_team: Team | None = None
            away_team: Team | None = None
            home_mapping_status = 'not_attempted'
            away_mapping_status = 'not_attempted'
            match: Match | None = None
            matched_competition_code: str | None = None

            if competition_hint is not None and competition_hint in competition_set:
                home_team, home_mapping_status = _resolve_odds_team_with_status(
                    db,
                    source_name=event.home_team_name,
                    all_teams=all_teams,
                )
                away_team, away_mapping_status = _resolve_odds_team_with_status(
                    db,
                    source_name=event.away_team_name,
                    all_teams=all_teams,
                )
                if home_team is not None and away_team is not None:
                    match_result = _find_scheduled_match(
                        db,
                        competition_codes=[competition_hint],
                        home_team_id=home_team.id,
                        away_team_id=away_team.id,
                        event_kickoff=event.kickoff_utc,
                    )
                    if match_result:
                        match, matched_competition_code = match_result

            event_contexts.append(
                _OddsRefreshEventContext(
                    event=event,
                    event_source=event_source,
                    original_rank=index,
                    competition_hint=competition_hint,
                    home_team=home_team,
                    away_team=away_team,
                    home_mapping_status=home_mapping_status,
                    away_mapping_status=away_mapping_status,
                    match=match,
                    matched_competition_code=matched_competition_code,
                )
            )

        latest_snapshot_by_match_bookmaker = _load_latest_api_snapshot_by_match_bookmaker(
            db,
            match_ids=[int(context.match.id) for context in event_contexts if context.match is not None],
            bookmakers=self._odds_api_bookmakers,
        )
        for context in event_contexts:
            baseline_bucket, missing_recent_bookmakers = _classify_baseline_bucket(
                match=context.match,
                kickoff_utc=context.event.kickoff_utc,
                now_utc=now_utc,
                settings=self._settings,
                bookmakers=self._odds_api_bookmakers,
                latest_snapshot_by_key=latest_snapshot_by_match_bookmaker,
            )
            context.baseline_bucket = baseline_bucket
            context.missing_recent_bookmakers = missing_recent_bookmakers

        baseline_priority = {
            'zero': 0,
            'one': 1,
            'stale': 2,
            None: 3,
        }
        event_contexts.sort(
            key=lambda context: (
                baseline_priority[context.baseline_bucket],
                context.original_rank,
            )
        )
        baseline_context_total = sum(
            1
            for context in event_contexts
            if context.match is not None and context.baseline_bucket is not None
        )

        matched_events = 0
        baseline_targeted = 0
        skipped_mapping = 0
        skipped_mapping_ambiguous = 0
        skipped_no_match = 0
        skipped_no_odds = 0
        unmapped_team_names: list[str] = []
        for context in event_contexts:
            event = context.event
            event_source = context.event_source
            self._bump_diagnostic(event_source, 'events_seen')
            if matched_events >= max_events_limit:
                self._bump_diagnostic(event_source, 'discard_max_events_reached')
                self._add_warning(
                    f'provider={event_source} code=max_events_reached '
                    f'scope=events matched={matched_events} max={max_events_limit}'
                )
                logger.info(
                    'reached max events per refresh (%d), stopping',
                    max_events_limit,
                )
                break

            primary_blocked = self._odds_provider.rate_limited
            fallback_blocked = all(provider.rate_limited for _, provider in self._iter_secondary_providers())
            if primary_blocked and fallback_blocked:
                self._bump_diagnostic(event_source, 'discard_rate_limited')
                self._add_warning(f'provider={event_source} code=http_429 scope=odds partial=1')
                break

            competition_hint = context.competition_hint
            if competition_hint is None:
                self._bump_diagnostic(event_source, 'events_without_competition_hint')
                self._bump_diagnostic(event_source, 'events_out_of_scope')
                self._bump_diagnostic(event_source, 'discard_competition_out_of_scope')
                continue

            if competition_hint not in competition_set:
                self._bump_diagnostic(event_source, 'events_out_of_scope')
                self._bump_diagnostic(event_source, 'discard_competition_out_of_scope')
                continue

            self._bump_diagnostic(event_source, 'events_in_scope')
            self._bump_diagnostic(event_source, f'events_competition_hint__{_diag_segment(competition_hint)}')

            home_team = context.home_team
            away_team = context.away_team
            home_mapping_status = context.home_mapping_status
            away_mapping_status = context.away_mapping_status
            if home_mapping_status == 'ambiguous':
                skipped_mapping_ambiguous += 1
                self._bump_diagnostic(event_source, 'team_mapping_ambiguous')
            elif home_mapping_status == 'not_found':
                self._bump_diagnostic(event_source, 'team_mapping_not_found')
            else:
                self._bump_diagnostic(event_source, 'team_mapping_resolved')

            if away_mapping_status == 'ambiguous':
                skipped_mapping_ambiguous += 1
                self._bump_diagnostic(event_source, 'team_mapping_ambiguous')
            elif away_mapping_status == 'not_found':
                self._bump_diagnostic(event_source, 'team_mapping_not_found')
            else:
                self._bump_diagnostic(event_source, 'team_mapping_resolved')

            if not home_team or not away_team:
                skipped_mapping += 1
                self._bump_diagnostic(event_source, 'discard_mapping_failure')
                if not home_team and event.home_team_name not in unmapped_team_names:
                    unmapped_team_names.append(event.home_team_name)
                if not away_team and event.away_team_name not in unmapped_team_names:
                    unmapped_team_names.append(event.away_team_name)
                continue

            ensure_team_map(db, 'odds-api', event.home_team_name, home_team.id)
            ensure_team_map(db, 'odds-api', event.away_team_name, away_team.id)

            if context.match is None:
                skipped_no_match += 1
                self._bump_diagnostic(event_source, 'events_without_match')
                self._bump_diagnostic(event_source, 'discard_match_link_missing')
                continue
            match = context.match
            matched_competition_code = context.matched_competition_code or competition_hint

            if context.baseline_bucket is not None:
                baseline_targeted += 1
                self._bump_diagnostic(ODDS_API_SOURCE, 'baseline_matches_targeted')
                baseline_metric_key = {
                    'zero': 'baseline_matches_zero_bookmakers',
                    'one': 'baseline_matches_one_bookmaker',
                    'stale': 'baseline_matches_stale',
                }[context.baseline_bucket]
                self._bump_diagnostic(ODDS_API_SOURCE, baseline_metric_key)
                for bookmaker in context.missing_recent_bookmakers:
                    self._bump_diagnostic(ODDS_API_SOURCE, f'baseline_missing_bookmaker__{_diag_segment(bookmaker)}')

            odds_lines: list[tuple[OddsLine, str]] = []
            market_unavailable_by_source: dict[str, set[str]] = defaultdict(set)
            bookmaker_empty_by_source: dict[str, set[str]] = defaultdict(set)
            request_failures_by_source: dict[str, set[str]] = defaultdict(set)

            # Fetch ALL available odds for this event across configured bookmakers.
            for bookmaker in self._odds_api_bookmakers:
                owner_lines: list[OddsLine] = []
                if event_source == ODDS_API_SOURCE:
                    owner_lines = self._odds_provider.fetch_all_odds_for_event(
                        event.event_id,
                        bookmaker=bookmaker,
                        requested_market_keys=requested_market_keys,
                    )
                    odds_lines.extend((line, ODDS_API_SOURCE) for line in owner_lines)
                    _consume_market_audits(
                        self._odds_provider,
                        source=ODDS_API_SOURCE,
                        market_unavailable_by_source=market_unavailable_by_source,
                        bookmaker_empty_by_source=bookmaker_empty_by_source,
                        request_failures_by_source=request_failures_by_source,
                    )
                else:
                    owner = self._get_secondary_provider_by_source(event_source)
                    if owner is not None:
                        owner_lines = owner.fetch_all_odds_for_event(
                            event.event_id,
                            bookmaker=bookmaker,
                            requested_market_keys=requested_market_keys,
                        )
                        odds_lines.extend((line, event_source) for line in owner_lines)
                        _consume_market_audits(
                            owner,
                            source=event_source,
                            market_unavailable_by_source=market_unavailable_by_source,
                            bookmaker_empty_by_source=bookmaker_empty_by_source,
                            request_failures_by_source=request_failures_by_source,
                        )

                missing_owner_market_keys = _missing_requested_market_keys(
                    owner_lines,
                    requested_market_keys=requested_market_keys,
                )
                if missing_owner_market_keys:
                    fallback_providers = list(self._iter_secondary_providers())
                    if event_source != ODDS_API_SOURCE:
                        fallback_providers = [
                            (secondary_source, secondary_provider)
                            for secondary_source, secondary_provider in fallback_providers
                            if secondary_source != event_source
                        ]
                    for secondary_source, secondary_provider in fallback_providers:
                        fallback_lookup = secondary_event_lookup_by_source.get(secondary_source, {})
                        fallback_match_event = _find_fallback_event(
                            primary_event=event,
                            fallback_lookup=fallback_lookup,
                        )
                        if fallback_match_event is None:
                            continue
                        fallback_lines = secondary_provider.fetch_all_odds_for_event(
                            fallback_match_event.event_id,
                            bookmaker=bookmaker,
                            requested_market_keys=missing_owner_market_keys,
                        )
                        if fallback_lines:
                            self._bump_diagnostic(secondary_source, 'events_fallback_used')
                            odds_lines.extend((line, secondary_source) for line in fallback_lines)
                        _consume_market_audits(
                            secondary_provider,
                            source=secondary_source,
                            market_unavailable_by_source=market_unavailable_by_source,
                            bookmaker_empty_by_source=bookmaker_empty_by_source,
                            request_failures_by_source=request_failures_by_source,
                        )

                self._collect_provider_warnings()
                all_secondaries_blocked = all(provider.rate_limited for _, provider in self._iter_secondary_providers())
                if self._odds_provider.rate_limited and all_secondaries_blocked:
                    break
            odds_lines = _dedupe_odds_lines_by_priority(odds_lines)
            event_coverage_degraded = bool(market_unavailable_by_source or bookmaker_empty_by_source)
            if not odds_lines:
                skipped_no_odds += 1
                self._bump_diagnostic(event_source, 'events_without_odds')
                self._bump_diagnostic(event_source, 'discard_no_odds_payload')
                if event_coverage_degraded:
                    for source in sorted(set(market_unavailable_by_source) | set(bookmaker_empty_by_source)):
                        self._bump_diagnostic(source, 'events_without_usable_lines')
                continue

            event_markets_by_source: dict[str, set[str]] = defaultdict(set)
            event_bookmakers_by_source: dict[str, set[str]] = defaultdict(set)
            for line, line_source in odds_lines:
                event_markets_by_source[line_source].add(line.market_key)
                event_bookmakers_by_source[line_source].add(line.bookmaker)
            for source, source_markets in event_markets_by_source.items():
                for market in sorted(source_markets):
                    self._bump_diagnostic(source, f'events_with_market__{_diag_segment(market)}')
            for source, source_bookmakers in event_bookmakers_by_source.items():
                for bookmaker in sorted(source_bookmakers):
                    self._bump_diagnostic(source, f'events_with_bookmaker__{_diag_segment(bookmaker)}')

            # Filter to requested markets
            inserted_for_event = 0
            inserted_markets_by_source: dict[str, set[str]] = defaultdict(set)
            inserted_bookmakers_by_source: dict[str, set[str]] = defaultdict(set)
            for line, line_source in odds_lines:
                if line.market_key not in requested_market_keys:
                    continue

                db.add(
                    OddsSnapshot(
                        match_id=match.id,
                        bookmaker=line.bookmaker,
                        market_key=line.market_key,
                        selection=line.selection,
                        line=line.line,
                        odds_decimal=line.odds_decimal,
                        captured_at=line.captured_at,
                        source=line_source,
                    )
                )
                counts[matched_competition_code] += 1
                self._bump_diagnostic(line_source, 'odds_snapshots_inserted')
                self._bump_diagnostic(line_source, f'odds_snapshots_inserted_market__{_diag_segment(line.market_key)}')
                self._bump_diagnostic(line_source, f'odds_snapshots_inserted_bookmaker__{_diag_segment(line.bookmaker)}')
                inserted_for_event += 1
                inserted_markets_by_source[line_source].add(line.market_key)
                inserted_bookmakers_by_source[line_source].add(line.bookmaker)

            if inserted_for_event == 0:
                self._bump_diagnostic(event_source, 'discard_no_requested_market_lines')
            else:
                self._bump_diagnostic(event_source, 'events_with_insertions')
                if event_coverage_degraded:
                    for source in sorted(set(market_unavailable_by_source) | set(bookmaker_empty_by_source)):
                        self._bump_diagnostic(source, 'events_partial_insertion')
                for source, source_markets in inserted_markets_by_source.items():
                    for market in sorted(source_markets):
                        self._bump_diagnostic(source, f'events_inserted_market__{_diag_segment(market)}')
                for source, source_bookmakers in inserted_bookmakers_by_source.items():
                    for bookmaker in sorted(source_bookmakers):
                        self._bump_diagnostic(source, f'events_inserted_bookmaker__{_diag_segment(bookmaker)}')

            matched_events += 1
            self._bump_diagnostic(event_source, 'events_matched')

        baseline_deferred = max(0, baseline_context_total - baseline_targeted)
        if baseline_deferred > 0:
            self._bump_diagnostic(ODDS_API_SOURCE, 'baseline_matches_deferred', baseline_deferred)

        if skipped_mapping:
            teams_detail = f' teams={",".join(unmapped_team_names[:10])}' if unmapped_team_names else ''
            self._add_warning(f'provider=odds-api.io code=team_mapping_miss scope=events count={skipped_mapping}{teams_detail}')
        if skipped_mapping_ambiguous:
            self._add_warning(f'provider=odds-api.io code=team_mapping_ambiguous scope=events count={skipped_mapping_ambiguous}')
        if skipped_no_match:
            self._add_warning(f'provider=odds-api.io code=match_link_miss scope=events count={skipped_no_match}')
        if skipped_no_odds:
            self._add_warning(f'provider=odds-api.io code=odds_missing scope=events count={skipped_no_odds}')

        any_odds_provider_rate_limited = self._odds_provider.rate_limited
        if self._odds_provider.rate_limited:
            self._bump_diagnostic(ODDS_API_SOURCE, 'rate_limited_runs')
        for secondary_source, secondary_provider in self._iter_secondary_providers():
            if secondary_provider.rate_limited:
                any_odds_provider_rate_limited = True
                self._bump_diagnostic(secondary_source, 'rate_limited_runs')

        db.commit()
        self._collect_provider_warnings()
        logger.info('refresh_odds_stake completed counts=%s rate_limited=%s', counts, any_odds_provider_rate_limited)
        return counts


def _infer_competition_code(event: OddsApiEvent) -> str | None:
    league_name = (event.league_name or '').strip().lower()
    if not league_name:
        return None

    if any(tag in league_name for tag in ('women', 'u19', 'u21', 'u23', 'youth', 'reserve')):
        return None

    if (
        league_name == 'wc'
        or 'fifa world cup' in league_name
        or 'world cup 2026' in league_name
        or 'soccer - fifa world cup' in league_name
    ):
        return CompetitionCode.WC.value

    # UEFA only: avoid false positives like "championship" or AFC/CAF variants.
    if 'champions league' in league_name:
        has_non_uefa_hint = any(tag in league_name for tag in ('afc', 'caf', 'concacaf', 'ofc'))
        if not has_non_uefa_hint:
            return CompetitionCode.CL.value

    # Restrict LaLiga inference to explicit Spain/LaLiga terms.
    if (
        'laliga2' in league_name
        or 'laliga 2' in league_name
        or 'la liga 2' in league_name
        or 'hypermotion' in league_name
        or 'segunda' in league_name
        or 'copa de la liga' in league_name
    ):
        return None
    if league_name in {'la liga', 'laliga'} or league_name.startswith('la liga ') or league_name.startswith('laliga '):
        return CompetitionCode.PD.value
    if 'spain' in league_name and ('la liga' in league_name or 'laliga' in league_name):
        return CompetitionCode.PD.value
    if 'spain' in league_name and ('primera division' in league_name or 'primera división' in league_name):
        return CompetitionCode.PD.value
    if (
        'premier league 2' in league_name
        or 'premier league cup' in league_name
        or 'northern premier' in league_name
        or 'southern premier' in league_name
        or 'premiership' in league_name
        or 'amateur' in league_name
        or 'u18' in league_name
    ):
        return None
    if (
        league_name == 'epl'
        or league_name == 'premier league'
        or 'english premier league' in league_name
        or ('england' in league_name and 'epl' in league_name)
        or ('england' in league_name and 'premier league' in league_name)
    ):
        return CompetitionCode.EPL.value
    return None


def _diag_segment(raw: str) -> str:
    """Normalize dynamic metric segments to a safe lowercase token."""
    return ''.join(ch if ch.isalnum() else '_' for ch in raw.strip().lower())


def _count_prefixed_metrics(metrics: dict[str, int], prefix: str) -> int:
    """Count distinct metric keys with positive values for a given prefix."""
    return sum(1 for key, value in metrics.items() if key.startswith(prefix) and int(value) > 0)


def _load_latest_api_snapshot_by_match_bookmaker(
    db: Session,
    *,
    match_ids: list[int],
    bookmakers: list[str],
) -> dict[tuple[int, str], datetime]:
    if not match_ids or not bookmakers:
        return {}

    rows = db.execute(
        select(
            OddsSnapshot.match_id,
            OddsSnapshot.bookmaker,
            func.max(OddsSnapshot.captured_at).label('last_snapshot_at'),
        )
        .where(
            OddsSnapshot.match_id.in_(match_ids),
            OddsSnapshot.source.in_(ODDS_SNAPSHOT_SOURCES),
            OddsSnapshot.bookmaker.in_(bookmakers),
        )
        .group_by(OddsSnapshot.match_id, OddsSnapshot.bookmaker)
    ).all()

    latest_by_key: dict[tuple[int, str], datetime] = {}
    for row in rows:
        captured_at = row.last_snapshot_at
        if captured_at is None:
            continue
        latest_by_key[(int(row.match_id), str(row.bookmaker))] = captured_at.astimezone(timezone.utc)
    return latest_by_key


def _freshness_delta_for_kickoff(*, kickoff_utc: datetime, now_utc: datetime, settings: Settings) -> timedelta:
    hours_to_kickoff = max(0.0, (kickoff_utc.astimezone(timezone.utc) - now_utc).total_seconds() / 3600.0)
    hot_window_hours = max(1, int(settings.SMART_ODDS_POLLING_HOT_WINDOW_HOURS))
    warm_window_hours = max(hot_window_hours, int(settings.SMART_ODDS_POLLING_WARM_WINDOW_HOURS))
    if hours_to_kickoff <= hot_window_hours:
        minutes = max(1, int(settings.SMART_ODDS_POLLING_FRESH_HOT_MINUTES))
    elif hours_to_kickoff <= warm_window_hours:
        minutes = max(1, int(settings.SMART_ODDS_POLLING_FRESH_WARM_MINUTES))
    else:
        minutes = max(1, int(settings.SMART_ODDS_POLLING_FRESH_IDLE_MINUTES))
    return timedelta(minutes=minutes)


def _classify_baseline_bucket(
    *,
    match: Match | None,
    kickoff_utc: datetime,
    now_utc: datetime,
    settings: Settings,
    bookmakers: list[str],
    latest_snapshot_by_key: dict[tuple[int, str], datetime],
) -> tuple[str | None, tuple[str, ...]]:
    if match is None:
        return None, ()

    kickoff_utc = kickoff_utc.astimezone(timezone.utc)
    if kickoff_utc > now_utc + timedelta(hours=_BASELINE_COVERAGE_WINDOW_HOURS):
        return None, ()

    freshness_delta = _freshness_delta_for_kickoff(kickoff_utc=kickoff_utc, now_utc=now_utc, settings=settings)
    recent_cutoff = now_utc - freshness_delta
    recent_bookmakers: set[str] = set()
    existing_bookmakers: set[str] = set()

    for bookmaker in bookmakers:
        last_snapshot_at = latest_snapshot_by_key.get((int(match.id), bookmaker))
        if last_snapshot_at is None:
            continue
        existing_bookmakers.add(bookmaker)
        if last_snapshot_at >= recent_cutoff:
            recent_bookmakers.add(bookmaker)

    missing_recent = tuple(bookmaker for bookmaker in bookmakers if bookmaker not in recent_bookmakers)
    if not recent_bookmakers:
        if existing_bookmakers:
            return 'stale', missing_recent
        return 'zero', missing_recent
    if len(recent_bookmakers) == 1:
        return 'one', missing_recent
    return None, ()


def _odds_line_priority(source: str) -> int:
    return int(ODDS_SOURCE_PRIORITY.get(source.strip().lower(), 0))


def _dedupe_odds_lines_by_priority(lines: list[tuple[OddsLine, str]]) -> list[tuple[OddsLine, str]]:
    """Keep one line per bookmaker+market+selection+line using recency+source priority."""
    best_by_key: dict[tuple[str, str, str, float], tuple[OddsLine, str]] = {}
    for line, source in lines:
        key = (
            line.bookmaker.strip().lower(),
            line.market_key.strip().upper(),
            line.selection.strip().upper(),
            float(line.line),
        )
        current = best_by_key.get(key)
        if current is None:
            best_by_key[key] = (line, source)
            continue
        current_line, current_source = current
        if line.captured_at > current_line.captured_at:
            best_by_key[key] = (line, source)
            continue
        if line.captured_at == current_line.captured_at and _odds_line_priority(source) > _odds_line_priority(current_source):
            best_by_key[key] = (line, source)
    return list(best_by_key.values())


def _missing_requested_market_keys(
    lines: list[OddsLine],
    *,
    requested_market_keys: set[str],
) -> set[str]:
    """Return requested markets still missing or incomplete in the current line set."""
    if not requested_market_keys:
        return set()

    selections_by_market: dict[str, set[str]] = defaultdict(set)
    for line in lines:
        market_key = line.market_key.strip().upper()
        selection = line.selection.strip().upper()
        if not market_key:
            continue
        selections_by_market[market_key].add(selection)

    missing_market_keys: set[str] = set()
    for market_key in requested_market_keys:
        normalized_market_key = market_key.strip().upper()
        if not normalized_market_key:
            continue
        seen_selections = selections_by_market.get(normalized_market_key, set())
        required_selections = _required_market_selections(normalized_market_key)
        if not required_selections:
            if not seen_selections:
                missing_market_keys.add(normalized_market_key)
            continue
        if not required_selections.issubset(seen_selections):
            missing_market_keys.add(normalized_market_key)

    return missing_market_keys


def _required_market_selections(market_key: str) -> set[str]:
    normalized_market_key = market_key.strip().upper()
    if normalized_market_key.startswith('OU_'):
        return {'OVER', 'UNDER'}
    return set(_MARKET_REQUIRED_SELECTIONS.get(normalized_market_key, set()))


def _parse_csv_tokens(raw: str, *, default: list[str] | None = None) -> list[str]:
    """Parse a CSV string into unique lowercase tokens preserving order."""
    tokens: list[str] = []
    seen: set[str] = set()
    for item in str(raw or '').split(','):
        clean = item.strip().lower()
        if not clean or clean in seen:
            continue
        seen.add(clean)
        tokens.append(clean)
    if tokens:
        return tokens
    return list(default or [])


def _normalize_football_match_status(raw_status: str | None) -> MatchStatus:
    normalized = str(raw_status or '').strip().upper()
    if normalized in {MatchStatus.FINISHED.value, 'AWARDED'}:
        return MatchStatus.FINISHED
    if normalized == MatchStatus.POSTPONED.value:
        return MatchStatus.POSTPONED
    return MatchStatus.SCHEDULED


def _build_sportmonks_raw_payload(
    *,
    row: Any,
    competition_code: str,
    season: int,
) -> dict[str, Any]:
    payload = row.raw_payload if isinstance(row.raw_payload, dict) else {}
    if payload:
        return payload
    return {
        'provider_fixture_id': row.provider_fixture_id,
        'competition_code': competition_code,
        'season': season,
        'kickoff_utc': row.kickoff_utc.isoformat() if row.kickoff_utc else None,
        'home_team_name': row.home_team_name,
        'away_team_name': row.away_team_name,
        'home_xg': row.home_xg,
        'away_xg': row.away_xg,
    }


def _stable_payload_hash(payload: dict[str, Any]) -> str:
    canonical = json.dumps(
        payload,
        sort_keys=True,
        ensure_ascii=True,
        separators=(',', ':'),
        default=str,
    )
    return hashlib.sha1(canonical.encode('utf-8')).hexdigest()


def _normalize_sportmonks_metric_rows(row: Any) -> list[dict[str, Any]]:
    normalized: list[dict[str, Any]] = []
    metric_rows = row.metric_rows if isinstance(row.metric_rows, list) else []
    for raw in metric_rows:
        if not isinstance(raw, dict):
            continue
        metric_key = str(raw.get('metric_key') or '').strip().lower()
        metric_value = _coerce_metric_float(raw.get('metric_value'))
        if not metric_key or metric_value is None:
            continue
        normalized.append(
            {
                'metric_key': metric_key,
                'metric_value': metric_value,
                'side': _normalize_metric_token(raw.get('side'), fallback='') or '',
                'period_key': _normalize_metric_token(raw.get('period_key'), fallback='') or '',
                'participant_scope': _normalize_metric_token(raw.get('participant_scope')),
                'participant_name': _normalize_metric_identity(raw.get('participant_name')),
                'source_path': _normalize_metric_text(raw.get('source_path')),
            }
        )

    if normalized:
        return normalized

    home_xg = _coerce_metric_float(getattr(row, 'home_xg', None))
    away_xg = _coerce_metric_float(getattr(row, 'away_xg', None))
    fallback: list[dict[str, Any]] = []
    if home_xg is not None:
        fallback.append(
            {
                'metric_key': 'expected_goals',
                'metric_value': home_xg,
                'side': 'HOME',
                'period_key': 'FT',
                'participant_scope': 'TEAM',
                'participant_name': 'home',
                'source_path': 'fallback_xg',
            }
        )
    if away_xg is not None:
        fallback.append(
            {
                'metric_key': 'expected_goals',
                'metric_value': away_xg,
                'side': 'AWAY',
                'period_key': 'FT',
                'participant_scope': 'TEAM',
                'participant_name': 'away',
                'source_path': 'fallback_xg',
            }
        )
    if home_xg is not None and away_xg is not None:
        fallback.append(
            {
                'metric_key': 'expected_goals_total',
                'metric_value': home_xg + away_xg,
                'side': 'MATCH',
                'period_key': 'FT',
                'participant_scope': 'MATCH',
                'participant_name': 'match',
                'source_path': 'fallback_xg',
            }
        )
    return fallback


def _coerce_metric_float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip()
    if not text:
        return None
    text = text.replace(',', '.')
    try:
        return float(text)
    except ValueError:
        return None


def _normalize_metric_token(value: Any, *, fallback: str | None = None) -> str | None:
    if value is None:
        return fallback
    text = str(value).strip().upper()
    return text or fallback


def _normalize_metric_identity(value: Any) -> str:
    if value is None:
        return ''
    text = str(value).strip()
    return text or ''


def _normalize_metric_text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _resolve_odds_team_with_status(
    db: Session,
    *,
    source_name: str,
    all_teams: list[Team],
) -> tuple[Team | None, str]:
    """Resolve odds-api team and classify unresolved cases."""
    team = resolve_team(db, 'odds-api', source_name, _all_teams=all_teams)
    if team is not None:
        return team, 'resolved'
    return None, _mapping_status_from_candidates(source_name, all_teams)


def _mapping_status_from_candidates(source_name: str, all_teams: list[Team]) -> str:
    canonical = canonical_team_name(source_name)
    if not canonical:
        return 'not_found'

    candidate_ids: set[int] = set()
    for candidate in all_teams:
        names = [candidate.official_name, *candidate.aliases]
        canonicals = [canonical_team_name(value) for value in names if value]
        for team_canonical in canonicals:
            if not team_canonical:
                continue
            if canonical_fuzzy_match(canonical, team_canonical):
                candidate_ids.add(candidate.id)
                break

    if len(candidate_ids) > 1:
        return 'ambiguous'
    return 'not_found'


def _find_scheduled_match(
    db: Session,
    *,
    competition_codes: list[str],
    home_team_id: int,
    away_team_id: int,
    event_kickoff: datetime,
) -> tuple[Match, str] | None:
    if not competition_codes:
        return None

    tolerance = timedelta(hours=24)
    stmt = (
        select(Match, Competition.code)
        .join(Competition, Competition.id == Match.competition_id)
        .where(
            Competition.code.in_(competition_codes),
            Match.status == MatchStatus.SCHEDULED,
            Match.home_team_id == home_team_id,
            Match.away_team_id == away_team_id,
            Match.kickoff_utc >= event_kickoff - tolerance,
            Match.kickoff_utc <= event_kickoff + tolerance,
        )
    )
    candidates = list(db.execute(stmt).all())
    if not candidates:
        return None

    candidates.sort(key=lambda item: abs((item.Match.kickoff_utc - event_kickoff).total_seconds()))
    picked = candidates[0]
    return picked.Match, picked.code


def _build_fallback_event_lookup(events: list[OddsApiEvent]) -> dict[tuple[str, str, str], list[OddsApiEvent]]:
    lookup: dict[tuple[str, str, str], list[OddsApiEvent]] = defaultdict(list)
    for event in events:
        competition_code = _infer_competition_code(event) or ''
        home = canonical_team_name(event.home_team_name)
        away = canonical_team_name(event.away_team_name)
        if not home or not away:
            continue
        lookup[(competition_code, home, away)].append(event)
    for key in lookup:
        lookup[key].sort(key=lambda item: item.kickoff_utc)
    return dict(lookup)


def _find_fallback_event(
    *,
    primary_event: OddsApiEvent,
    fallback_lookup: dict[tuple[str, str, str], list[OddsApiEvent]],
    max_time_delta_hours: int = 6,
) -> OddsApiEvent | None:
    competition_code = _infer_competition_code(primary_event) or ''
    key = (
        competition_code,
        canonical_team_name(primary_event.home_team_name),
        canonical_team_name(primary_event.away_team_name),
    )
    candidates = fallback_lookup.get(key, [])
    if not candidates:
        return None
    max_delta = timedelta(hours=max(1, int(max_time_delta_hours)))
    best = min(candidates, key=lambda item: abs((item.kickoff_utc - primary_event.kickoff_utc).total_seconds()))
    if abs(best.kickoff_utc - primary_event.kickoff_utc) > max_delta:
        return None
    return best
