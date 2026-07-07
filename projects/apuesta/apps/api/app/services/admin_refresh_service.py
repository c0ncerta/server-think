from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Iterable

import httpx
from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Competition, Match, OddsSnapshot
from app.schemas import CompetitionCode, RefreshHealthSummary, RefreshRequest, RefreshResponse, RefreshSummaryItem
from app.services.ingest_observability_service import save_ingest_diagnostics_snapshot
from app.services.ingest_service import (
    DIAGNOSTICS_VERSION,
    FOOTBALL_DATA_SOURCE,
    ODDS_SNAPSHOT_SOURCES,
    IngestService,
    build_diagnostics_summary,
)

logger = logging.getLogger(__name__)


def build_refresh_health_summary(
    *,
    payload: RefreshRequest,
    items: Iterable[RefreshSummaryItem],
    warnings: list[str],
    diagnostics_summary: dict[str, int],
) -> RefreshHealthSummary:
    items_list = list(items)
    total_matches_upserted = sum(max(0, int(item.matches_upserted)) for item in items_list)
    odds_snapshots_inserted_total = sum(max(0, int(item.odds_snapshots_inserted)) for item in items_list)
    degraded_competitions = sorted(
        {
            code
            for warning in warnings
            for code in [_extract_warning_token(warning, prefix='competition=')]
            if 'code=payload_incomplete' in warning and code in {item.competition.value for item in items_list}
        }
    )
    football_payload_incomplete_count = max(0, int(diagnostics_summary.get('football_matches_missing_team_names', 0)))
    football_payload_incomplete_active_count = max(
        0,
        int(diagnostics_summary.get('football_matches_missing_team_names_active_window', 0)),
    )
    odds_mapping_miss_count = max(
        0,
        int(diagnostics_summary.get('odds_team_mapping_not_found', 0))
        + int(diagnostics_summary.get('odds_team_mapping_ambiguous', 0)),
    )
    odds_rate_limited = (
        int(diagnostics_summary.get('odds_rate_limited_runs', 0)) > 0
        or any('rate limit' in warning.lower() or 'http 429' in warning.lower() for warning in warnings)
    )
    odds_events_in_scope = max(0, int(diagnostics_summary.get('odds_events_in_scope', 0)))
    odds_events_matched = max(0, int(diagnostics_summary.get('odds_events_matched', 0)))
    odds_market_unavailable_count = max(0, int(diagnostics_summary.get('odds_market_unavailable', 0)))
    odds_bookmaker_empty_payload_count = max(0, int(diagnostics_summary.get('odds_bookmaker_empty_payload', 0)))
    odds_provider_request_failure_count = max(
        0,
        int(diagnostics_summary.get('odds_provider_request_failures', 0)),
    )
    odds_events_partial_insertion_count = max(
        0,
        int(diagnostics_summary.get('odds_events_partial_insertion', 0)),
    )
    odds_match_link_missing_count = max(0, int(diagnostics_summary.get('odds_discard_match_link_missing', 0)))
    odds_coverage_degraded = (
        odds_market_unavailable_count > 0 or odds_bookmaker_empty_payload_count > 0
    )

    critical_reasons: list[str] = []
    if payload.refresh_matches and football_payload_incomplete_active_count > 0:
        critical_reasons.append('competition_payload_degraded')

    if payload.refresh_odds:
        if odds_events_in_scope > 0 and odds_snapshots_inserted_total == 0:
            if odds_mapping_miss_count > 0:
                critical_reasons.append('mapping_coverage_low')
            if odds_match_link_missing_count > 0:
                critical_reasons.append('match_link_missing')
            if odds_rate_limited:
                critical_reasons.append('provider_rate_limited')
            if odds_provider_request_failure_count > 0:
                critical_reasons.append('provider_request_failed')
            if not critical_reasons and not odds_coverage_degraded and odds_events_matched > 0:
                critical_reasons.append('matches_present_but_no_odds')
        elif odds_snapshots_inserted_total == 0 and total_matches_upserted > 0 and odds_mapping_miss_count > 0:
            critical_reasons.append('mapping_coverage_low')

    return RefreshHealthSummary(
        is_partial=bool(critical_reasons),
        critical_reasons=sorted(set(critical_reasons)),
        degraded_competitions=[CompetitionCode(code) for code in degraded_competitions],
        football_data_payload_incomplete_count=football_payload_incomplete_count,
        odds_mapping_miss_count=odds_mapping_miss_count,
        odds_rate_limited=odds_rate_limited,
        odds_events_in_scope=odds_events_in_scope,
        odds_events_matched=odds_events_matched,
        odds_snapshots_inserted_total=odds_snapshots_inserted_total,
        odds_market_unavailable_count=odds_market_unavailable_count,
        odds_bookmaker_empty_payload_count=odds_bookmaker_empty_payload_count,
        odds_provider_request_failure_count=odds_provider_request_failure_count,
        odds_events_partial_insertion_count=odds_events_partial_insertion_count,
        tolerable_warning_count=len(warnings),
    )


def is_refresh_result_partial(result: RefreshResponse) -> bool:
    if result.refresh_health.is_partial:
        return True
    if not result.warnings:
        return False
    return bool(result.refresh_health.critical_reasons)


def run_admin_refresh(
    *,
    payload: RefreshRequest,
    db: Session,
    ingest_service: IngestService,
    odds_max_events_override: int | None = None,
    odds_competition_priority: dict[str, int] | None = None,
    odds_polling_tier: str | None = None,
    odds_polling_reason: str | None = None,
    odds_events_deferred_budget: int = 0,
) -> RefreshResponse:
    ingest_service.consume_warnings()  # clear stale warnings from previous runs
    ingest_service.consume_diagnostics()  # clear stale diagnostics from previous runs
    competition_codes = [code.value for code in payload.competitions]
    markets = [market.value for market in payload.markets]
    warnings: list[str] = []

    try:
        match_counts = (
            ingest_service.refresh_matches(
                db,
                competitions=competition_codes,
                season=payload.season,
                refresh_xg=payload.refresh_xg,
            )
            if payload.refresh_matches
            else {code: 0 for code in competition_codes}
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except httpx.HTTPStatusError as exc:
        db.rollback()
        status = exc.response.status_code if exc.response is not None else 502
        raise HTTPException(status_code=502, detail=f'Upstream provider error (HTTP {status}).') from exc
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail='Database conflict while refreshing data.') from exc

    try:
        odds_counts = (
            ingest_service.refresh_odds_stake(
                db,
                competitions=competition_codes,
                markets=markets,
                window_days=7,
                max_events_override=odds_max_events_override,
                competition_priority=odds_competition_priority,
                polling_tier=odds_polling_tier,
                polling_reason=odds_polling_reason,
                events_deferred_budget=odds_events_deferred_budget,
            )
            if payload.refresh_odds
            else {code: 0 for code in competition_codes}
        )
    except RuntimeError as exc:
        odds_counts = {code: 0 for code in competition_codes}
        warnings.append(f'Odds refresh skipped: {exc}')
    except httpx.HTTPStatusError as exc:
        db.rollback()
        status = exc.response.status_code if exc.response is not None else 502
        odds_counts = {code: 0 for code in competition_codes}
        if status == 429:
            warnings.append('Odds API rate limit exceeded (HTTP 429). Try again later.')
        else:
            warnings.append(f'Odds API error (HTTP {status}). Partial data may be available.')
    except IntegrityError as exc:
        db.rollback()
        odds_counts = {code: 0 for code in competition_codes}
        warnings.append('Database conflict while refreshing odds data.')

    odds_provider = ingest_service._odds_provider
    if hasattr(odds_provider, 'rate_limited') and odds_provider.rate_limited:
        warnings.append('Odds API rate limit reached — only partial odds data was loaded. Try again later.')
    for source, secondary_provider in ingest_service._iter_secondary_providers():
        if getattr(secondary_provider, 'rate_limited', False):
            warnings.append(
                f'Odds secondary provider rate limit reached ({source}) — some fallback data may be missing.'
            )

    warnings.extend(ingest_service.consume_warnings())
    warnings = list(dict.fromkeys(warnings))
    diagnostics = ingest_service.consume_diagnostics()
    diagnostics_summary = build_diagnostics_summary(diagnostics)

    refreshed_at = datetime.now(timezone.utc)
    diagnostics_run_id: int | None = None
    if payload.persist_diagnostics:
        try:
            diagnostics_row = save_ingest_diagnostics_snapshot(
                db,
                refreshed_at=refreshed_at,
                season=payload.season,
                competitions=competition_codes,
                markets=markets,
                refresh_matches=payload.refresh_matches,
                refresh_odds=payload.refresh_odds,
                warnings=warnings,
                diagnostics_version=DIAGNOSTICS_VERSION,
                diagnostics_summary=diagnostics_summary,
                diagnostics_payload=diagnostics,
            )
            diagnostics_run_id = diagnostics_row.id
            db.commit()
        except IntegrityError as exc:
            db.rollback()
            raise HTTPException(status_code=409, detail='Database conflict while persisting ingest diagnostics.') from exc

    items: list[RefreshSummaryItem] = []
    for code in competition_codes:
        last_sync = competition_last_activity(db, code)
        items.append(
            RefreshSummaryItem(
                competition=CompetitionCode(code),
                matches_upserted=match_counts.get(code, 0),
                odds_snapshots_inserted=odds_counts.get(code, 0),
                last_synced_at=last_sync,
            )
        )
    refresh_health = build_refresh_health_summary(
        payload=payload,
        items=items,
        warnings=warnings,
        diagnostics_summary=diagnostics_summary,
    )

    logger.info(
        'admin_refresh completed competitions=%s warnings=%s diagnostics=%s diagnostics_summary=%s refresh_health=%s',
        competition_codes,
        warnings,
        diagnostics,
        diagnostics_summary,
        refresh_health.model_dump(mode='json'),
    )
    return RefreshResponse(
        items=items,
        refreshed_at=refreshed_at,
        warnings=warnings,
        diagnostics=diagnostics,
        diagnostics_version=DIAGNOSTICS_VERSION,
        diagnostics_summary=diagnostics_summary,
        diagnostics_run_id=diagnostics_run_id,
        refresh_health=refresh_health,
    )


def competition_last_activity(db: Session, competition_code: str) -> datetime | None:
    football_last = db.scalar(
        select(func.max(Match.last_synced_at))
        .join(Competition, Competition.id == Match.competition_id)
        .where(Competition.code == competition_code, Match.source == FOOTBALL_DATA_SOURCE)
    )
    odds_last = db.scalar(
        select(func.max(OddsSnapshot.captured_at))
        .join(Match, Match.id == OddsSnapshot.match_id)
        .join(Competition, Competition.id == Match.competition_id)
        .where(Competition.code == competition_code, OddsSnapshot.source.in_(ODDS_SNAPSHOT_SOURCES))
    )
    if football_last and odds_last:
        return max(football_last, odds_last)
    return football_last or odds_last


def _extract_warning_token(warning: str, *, prefix: str) -> str | None:
    for token in warning.split():
        if token.startswith(prefix):
            value = token[len(prefix):].strip().upper()
            return value or None
    return None
