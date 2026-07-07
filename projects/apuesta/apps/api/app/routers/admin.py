from __future__ import annotations

import asyncio
import json
import logging
from datetime import date, datetime, timedelta, timezone
from typing import Any

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import and_, case, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.settings import get_settings
from app.database import SessionLocal, get_db
from app.dependencies import get_ingest_service, verify_admin
from app.models import (
    Competition,
    EvaluationReport,
    IngestDiagnosticsRun,
    Match,
    MatchStatus,
    OddsManual,
    OddsSnapshot,
    RefreshJob,
    Season,
    SportmonksFixtureRaw,
    Team,
)
from app.schemas import (
    ApiErrorResponse,
    AdminDataHealthCompetitionItem,
    AdminDataHealthMarketItem,
    AdminDataHealthResponse,
    AdminDriftBookmakerItem,
    AdminDriftCompetitionItem,
    AdminDriftMonitorResponse,
    AdminAllowlistItem,
    AdminAllowlistResponse,
    AdminAllowlistUpsertRequest,
    AdminEvaluationReportDetailResponse,
    AdminEvaluationReportsPurgeResponse,
    AdminEvaluationReportsResponse,
    AdminIngestDiagnosticsPurgeResponse,
    AdminIngestDiagnosticsRunDetailResponse,
    AdminIngestDiagnosticsRunsResponse,
    AdminMarketCatalogResponse,
    AdminOddsMappingDebugResponse,
    AdminUnmappedTeamItem,
    AdminUnmappedTeamsResponse,
    AdminOpsGateCheck,
    AdminOpsGateResponse,
    AdminPipelineVerificationPhase,
    AdminPipelineVerificationResponse,
    AdminStatusResponse,
    CompetitionCode,
    IngestDiagnosticsCatalogResponse,
    MarketKey,
    AdminRefreshJobsDriftSummary,
    RefreshRequest,
    RefreshJobCreateResponse,
    RefreshJobResponse,
    RefreshJobStatus,
    RefreshResponse,
    SchedulerStatusResponse,
    SportmonksBackfillItem,
    SportmonksBackfillRequest,
    SportmonksBackfillResponse,
    SourceStatusItem,
    VerificationStatus,
)
from app.services.admin_auth_service import list_admin_allowlist, upsert_admin_allowlist_entry
from app.services.admin_runtime_service import (
    AdminRuntimeUnavailableError,
    create_refresh_job,
    get_scheduler_status,
    start_scheduler,
    stop_scheduler,
)
from app.services.evaluation_service import (
    get_evaluation_report_detail,
    list_evaluation_report_summaries,
    purge_evaluation_reports,
)
from app.services.odds_mapping_debug_service import (
    build_admin_odds_mapping_debug_response,
)
from app.services.ingest_service import (
    DIAGNOSTICS_VERSION,
    FOOTBALL_DATA_SOURCE,
    ODDS_SNAPSHOT_SOURCES,
    IngestService,
    build_diagnostics_catalog,
    build_diagnostics_summary,
)
from app.services.ingest_observability_service import (
    compute_drift_status,
    compute_ops_gate_status,
    freshness_score,
    get_ingest_diagnostics_run_detail,
    list_ingest_diagnostics_runs,
    merge_verification_status,
    purge_ingest_diagnostics_runs,
    safe_ratio,
)
from app.services.admin_refresh_service import run_admin_refresh
from app.services.market_catalog_service import (
    build_market_catalog,
    collect_market_readiness_evidence,
)
from app.services.refresh_job_service import (
    RedisRefreshJobCoordinator,
    RefreshJobConflictError,
    get_refresh_job_response,
    summarize_refresh_jobs_window,
)
from app.services.runtime_registry import get_refresh_job_coordinator

logger = logging.getLogger(__name__)
settings = get_settings()
_DEFAULT_SEASON = settings.refresh_season()


def _error_responses(*status_codes: int) -> dict[int, dict[str, type[ApiErrorResponse]]]:
    return {status_code: {'model': ApiErrorResponse} for status_code in status_codes}

router = APIRouter(
    prefix='/api/v1/admin',
    tags=['admin'],
    dependencies=[Depends(verify_admin)],
    responses=_error_responses(401),
)


def _sse_message(event: str, payload: dict[str, Any]) -> str:
    return f'event: {event}\ndata: {json.dumps(payload)}\n\n'


def _coverage_or_none(numerator: int, denominator: int) -> float | None:
    if denominator <= 0:
        return None
    return safe_ratio(numerator, denominator)


def _compute_health_score(
    *,
    xg_coverage_pct: float | None,
    odds_coverage_pct: float | None,
    freshness_health: float,
) -> float:
    weighted_values: list[tuple[float, float]] = []
    if xg_coverage_pct is not None:
        weighted_values.append((0.40, xg_coverage_pct))
    if odds_coverage_pct is not None:
        weighted_values.append((0.50, odds_coverage_pct))
    weighted_values.append((0.10, freshness_health))
    total_weight = sum(weight for weight, _ in weighted_values)
    if total_weight <= 0:
        return 0.0
    return max(
        0.0,
        min(1.0, sum(weight * value for weight, value in weighted_values) / total_weight),
    )


async def _stream_refresh_job_events(request: Request, job_id: int):
    with SessionLocal() as db:
        initial = get_refresh_job_response(db, job_id=job_id)
    if initial is None:
        raise HTTPException(status_code=404, detail='Refresh job not found.')

    yield _sse_message('snapshot', initial.model_dump(mode='json'))
    if initial.status.value in {
        RefreshJobStatus.succeeded.value,
        RefreshJobStatus.partial.value,
        RefreshJobStatus.failed.value,
    }:
        return

    coordinator = get_refresh_job_coordinator()
    if isinstance(coordinator, RedisRefreshJobCoordinator):
        pubsub = coordinator._client.pubsub(ignore_subscribe_messages=True)
        pubsub.subscribe(coordinator.event_channel(job_id))
        try:
            while True:
                if await request.is_disconnected():
                    return
                message = await asyncio.to_thread(pubsub.get_message, timeout=1.0)
                if not message:
                    yield ': keepalive\n\n'
                    continue
                raw_payload = message.get('data')
                try:
                    event = json.loads(raw_payload)
                except (TypeError, json.JSONDecodeError):
                    continue
                event_name = str(event.get('event') or 'update')
                job_payload = event.get('job')
                if not isinstance(job_payload, dict):
                    continue
                yield _sse_message(event_name, job_payload)
                if job_payload.get('status') in {
                    RefreshJobStatus.succeeded.value,
                    RefreshJobStatus.partial.value,
                    RefreshJobStatus.failed.value,
                }:
                    return
        finally:
            try:
                pubsub.close()
            except Exception:  # pragma: no cover - runtime cleanup only.
                logger.exception('Failed to close refresh job pubsub for job=%s', job_id)
        return

    previous_status = initial.status.value
    while True:
        if await request.is_disconnected():
            return
        await asyncio.sleep(1.0)
        with SessionLocal() as db:
            current = get_refresh_job_response(db, job_id=job_id)
        if current is None:
            return
        current_status = current.status.value
        if current_status != previous_status:
            yield _sse_message('update', current.model_dump(mode='json'))
            previous_status = current_status
        else:
            yield ': keepalive\n\n'
        if current_status in {
            RefreshJobStatus.succeeded.value,
            RefreshJobStatus.partial.value,
            RefreshJobStatus.failed.value,
        }:
            return


@router.post('/refresh', response_model=RefreshResponse, deprecated=True, responses=_error_responses(410))
def admin_refresh(
    payload: RefreshRequest,
    db: Session = Depends(get_db),
    ingest_service: IngestService = Depends(get_ingest_service),
) -> RefreshResponse:
    payload = payload.model_copy(update={'persist_diagnostics': True})
    if not settings.ADMIN_SYNC_REFRESH_ENABLED:
        raise HTTPException(
            status_code=410,
            detail='Synchronous refresh has been retired. Use /api/v1/admin/refresh-jobs instead.',
        )
    logger.warning(
        'admin_sync_refresh_legacy_invoked competitions=%s season=%s refresh_matches=%s refresh_odds=%s',
        [competition.value for competition in payload.competitions],
        payload.season,
        payload.refresh_matches,
        payload.refresh_odds,
    )
    return run_admin_refresh(
        payload=payload,
        db=db,
        ingest_service=ingest_service,
    )


@router.post(
    '/refresh-jobs',
    response_model=RefreshJobCreateResponse,
    status_code=202,
    responses=_error_responses(409, 503),
)
def admin_create_refresh_job(
    payload: RefreshRequest,
    request: Request,
) -> RefreshJobCreateResponse:
    payload = payload.model_copy(update={'persist_diagnostics': True})
    try:
        return create_refresh_job(request, payload)
    except RefreshJobConflictError as exc:
        raise HTTPException(
            status_code=409,
            detail={
                'message': 'Another refresh job is already running.',
                'active_job_id': exc.active_job_id,
                'active_status': exc.active_status,
            },
        ) from exc
    except AdminRuntimeUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get('/refresh-jobs/{job_id}', response_model=RefreshJobResponse, responses=_error_responses(404))
def admin_get_refresh_job(
    job_id: int,
    db: Session = Depends(get_db),
) -> RefreshJobResponse:
    response = get_refresh_job_response(db, job_id=job_id)
    if response is None:
        raise HTTPException(status_code=404, detail='Refresh job not found.')
    return response


@router.get(
    '/refresh-jobs/{job_id}/events',
    responses=_error_responses(404),
)
async def admin_stream_refresh_job(
    job_id: int,
    request: Request,
):
    return StreamingResponse(
        _stream_refresh_job_events(request, job_id),
        media_type='text/event-stream',
        headers={
            'Cache-Control': 'no-cache, no-store, max-age=0',
            'Connection': 'keep-alive',
            'X-Accel-Buffering': 'no',
        },
    )


@router.post('/sportmonks-backfill', response_model=SportmonksBackfillResponse, responses=_error_responses(400, 409))
def admin_sportmonks_backfill(
    payload: SportmonksBackfillRequest,
    db: Session = Depends(get_db),
    ingest_service: IngestService = Depends(get_ingest_service),
) -> SportmonksBackfillResponse:
    ingest_service.consume_warnings()  # clear stale warnings
    ingest_service.consume_diagnostics()  # clear stale diagnostics

    started_at = datetime.now(timezone.utc)
    try:
        raw_items = ingest_service.backfill_sportmonks_xg(
            db,
            competitions=[code.value for code in payload.competitions],
            season_from=payload.season_from,
            season_to=payload.season_to,
            incremental=payload.incremental,
            lookback_days=payload.lookback_days,
            overwrite_existing=payload.overwrite_existing,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail='Database conflict while backfilling Sportmonks data.') from exc

    finished_at = datetime.now(timezone.utc)
    warnings = list(dict.fromkeys(ingest_service.consume_warnings()))
    diagnostics = ingest_service.consume_diagnostics()
    diagnostics_summary = build_diagnostics_summary(diagnostics)

    items: list[SportmonksBackfillItem] = []
    for item in raw_items:
        competition_code = str(item.get('competition_code') or '').strip().upper()
        if competition_code not in {code.value for code in CompetitionCode}:
            continue
        fetch_from = item.get('fetch_from')
        fetch_to = item.get('fetch_to')
        if not isinstance(fetch_from, date) or not isinstance(fetch_to, date):
            continue
        items.append(
            SportmonksBackfillItem(
                competition=CompetitionCode(competition_code),
                season=int(item.get('season', payload.season_from)),
                fetch_from=fetch_from,
                fetch_to=fetch_to,
                rows_received=max(0, int(item.get('rows_received', 0))),
                raw_rows_upserted=max(0, int(item.get('raw_rows_upserted', 0))),
                metric_rows_upserted=max(0, int(item.get('metric_rows_upserted', 0))),
                rows_without_xg=max(0, int(item.get('rows_without_xg', 0))),
                rows_applied=max(0, int(item.get('rows_applied', 0))),
            )
        )

    return SportmonksBackfillResponse(
        started_at=started_at,
        finished_at=finished_at,
        items=items,
        warnings=warnings,
        diagnostics=diagnostics,
        diagnostics_version=DIAGNOSTICS_VERSION,
        diagnostics_summary=diagnostics_summary,
    )


@router.get('/data-health', response_model=AdminDataHealthResponse)
def admin_data_health(
    season: int = Query(default=_DEFAULT_SEASON, ge=2000, le=2100),
    competitions: list[CompetitionCode] = Query(default=[CompetitionCode.WC, CompetitionCode.PD, CompetitionCode.CL, CompetitionCode.EPL]),
    odds_lookback_hours: int = Query(default=48, ge=1, le=720),
    upcoming_window_days: int = Query(default=7, ge=1, le=60),
    db: Session = Depends(get_db),
) -> AdminDataHealthResponse:
    now_utc = datetime.now(timezone.utc)
    lookback_since = now_utc - timedelta(hours=odds_lookback_hours)
    upcoming_until = now_utc + timedelta(days=upcoming_window_days)
    stale_cutoff = now_utc - timedelta(hours=24)
    items: list[AdminDataHealthCompetitionItem] = []

    for competition_code in competitions:
        competition = db.scalar(select(Competition).where(Competition.code == competition_code.value).limit(1))
        if competition is None:
            items.append(
                AdminDataHealthCompetitionItem(
                    competition=competition_code,
                    season=season,
                    matches_total=0,
                    finished_matches=0,
                    finished_with_xg=0,
                    xg_coverage_pct=0.0,
                    upcoming_matches=0,
                    upcoming_with_odds=0,
                    odds_coverage_pct=None,
                    stale_scheduled_matches=0,
                    health_score=0.0,
                    health_status=VerificationStatus.FAIL,
                    market_coverage=[],
                    last_football_sync=None,
                    last_odds_snapshot=None,
                    last_sportmonks_ingest=None,
                )
            )
            continue

        season_row = db.scalar(
            select(Season)
            .where(Season.competition_id == competition.id, Season.year_start == season)
            .limit(1)
        )
        if season_row is None:
            items.append(
                AdminDataHealthCompetitionItem(
                    competition=competition_code,
                    season=season,
                    matches_total=0,
                    finished_matches=0,
                    finished_with_xg=0,
                    xg_coverage_pct=0.0,
                    upcoming_matches=0,
                    upcoming_with_odds=0,
                    odds_coverage_pct=None,
                    stale_scheduled_matches=0,
                    health_score=0.0,
                    health_status=VerificationStatus.FAIL,
                    market_coverage=[],
                    last_football_sync=None,
                    last_odds_snapshot=None,
                    last_sportmonks_ingest=db.scalar(
                        select(func.max(SportmonksFixtureRaw.ingested_at)).where(
                            SportmonksFixtureRaw.competition_code == competition_code.value,
                            SportmonksFixtureRaw.season_year == season,
                        )
                    ),
                )
            )
            continue

        base_filters = (
            Match.competition_id == competition.id,
            Match.season_id == season_row.id,
        )
        finished_filters = (*base_filters, Match.status == MatchStatus.FINISHED)
        upcoming_filters = (
            *base_filters,
            Match.status == MatchStatus.SCHEDULED,
            Match.kickoff_utc >= now_utc,
            Match.kickoff_utc <= upcoming_until,
        )

        matches_total = int(db.scalar(select(func.count()).select_from(Match).where(*base_filters)) or 0)
        finished_matches = int(db.scalar(select(func.count()).select_from(Match).where(*finished_filters)) or 0)
        finished_with_xg = int(
            db.scalar(
                select(func.count())
                .select_from(Match)
                .where(
                    *finished_filters,
                    Match.home_xg.is_not(None),
                    Match.away_xg.is_not(None),
                )
            )
            or 0
        )
        xg_coverage_pct = safe_ratio(finished_with_xg, finished_matches)

        upcoming_matches = int(db.scalar(select(func.count()).select_from(Match).where(*upcoming_filters)) or 0)
        stale_scheduled_matches = int(
            db.scalar(
                select(func.count())
                .select_from(Match)
                .where(
                    *base_filters,
                    Match.status == MatchStatus.SCHEDULED,
                    Match.kickoff_utc < stale_cutoff,
                )
            )
            or 0
        )
        upcoming_with_odds = int(
            db.scalar(
                select(func.count(func.distinct(Match.id)))
                .select_from(Match)
                .join(OddsSnapshot, OddsSnapshot.match_id == Match.id)
                .where(
                    *upcoming_filters,
                    OddsSnapshot.captured_at >= lookback_since,
                )
            )
            or 0
        )
        odds_coverage_pct = _coverage_or_none(upcoming_with_odds, upcoming_matches)

        market_coverage: list[AdminDataHealthMarketItem] = []
        for market in MarketKey:
            market_matches = int(
                db.scalar(
                    select(func.count(func.distinct(Match.id)))
                    .select_from(Match)
                    .join(OddsSnapshot, OddsSnapshot.match_id == Match.id)
                    .where(
                        *upcoming_filters,
                        OddsSnapshot.captured_at >= lookback_since,
                        OddsSnapshot.market_key == market.value,
                    )
                )
                or 0
            )
            last_market_snapshot = db.scalar(
                select(func.max(OddsSnapshot.captured_at))
                .select_from(OddsSnapshot)
                .join(Match, Match.id == OddsSnapshot.match_id)
                .where(
                    *base_filters,
                    OddsSnapshot.market_key == market.value,
                )
            )
            market_coverage.append(
                AdminDataHealthMarketItem(
                    market=market,
                    matches_with_odds=market_matches,
                    coverage_pct=safe_ratio(market_matches, upcoming_matches),
                    last_snapshot_at=last_market_snapshot,
                )
            )

        last_football_sync = db.scalar(
            select(func.max(Match.last_synced_at)).where(
                *base_filters,
                Match.source == FOOTBALL_DATA_SOURCE,
            )
        )
        last_odds_snapshot = db.scalar(
            select(func.max(OddsSnapshot.captured_at))
            .select_from(OddsSnapshot)
            .join(Match, Match.id == OddsSnapshot.match_id)
            .where(*base_filters)
        )
        last_sportmonks_ingest = db.scalar(
            select(func.max(SportmonksFixtureRaw.ingested_at)).where(
                SportmonksFixtureRaw.competition_code == competition_code.value,
                SportmonksFixtureRaw.season_year == season,
            )
        )

        football_freshness = freshness_score(
            last_football_sync,
            now_utc=now_utc,
            green_hours=36,
            amber_hours=168,
        )
        odds_freshness = freshness_score(
            last_odds_snapshot,
            now_utc=now_utc,
            green_hours=odds_lookback_hours,
            amber_hours=odds_lookback_hours * 3,
        )
        freshness_health = (football_freshness + odds_freshness) / 2.0

        health_score = _compute_health_score(
            xg_coverage_pct=xg_coverage_pct if finished_matches > 0 else None,
            odds_coverage_pct=odds_coverage_pct,
            freshness_health=freshness_health,
        )
        if health_score >= 0.75:
            health_status = VerificationStatus.PASS
        elif health_score >= 0.45:
            health_status = VerificationStatus.WARN
        else:
            health_status = VerificationStatus.FAIL

        items.append(
            AdminDataHealthCompetitionItem(
                competition=competition_code,
                season=season,
                matches_total=matches_total,
                finished_matches=finished_matches,
                finished_with_xg=finished_with_xg,
                xg_coverage_pct=xg_coverage_pct,
                upcoming_matches=upcoming_matches,
                upcoming_with_odds=upcoming_with_odds,
                odds_coverage_pct=odds_coverage_pct,
                stale_scheduled_matches=stale_scheduled_matches,
                health_score=health_score,
                health_status=health_status,
                market_coverage=market_coverage,
                last_football_sync=last_football_sync,
                last_odds_snapshot=last_odds_snapshot,
                last_sportmonks_ingest=last_sportmonks_ingest,
            )
        )

    return AdminDataHealthResponse(
        generated_at=now_utc,
        season=season,
        competitions=competitions,
        odds_lookback_hours=odds_lookback_hours,
        upcoming_window_days=upcoming_window_days,
        items=items,
    )


def _build_drift_signal_index(
    db: Session,
    *,
    season: int,
    window_start: datetime,
) -> dict[str, dict[str, int | bool]]:
    rows = list(
        db.scalars(
            select(IngestDiagnosticsRun)
            .where(
                IngestDiagnosticsRun.created_at >= window_start,
                IngestDiagnosticsRun.season == season,
            )
            .order_by(IngestDiagnosticsRun.created_at.desc())
            .limit(64)
        ).all()
    )
    index: dict[str, dict[str, int | bool]] = {}
    for row in rows:
        competitions = [
            str(value).strip().upper()
            for value in (row.competitions if isinstance(row.competitions, list) else [])
            if str(value).strip()
        ]
        warnings = [str(value) for value in (row.warnings if isinstance(row.warnings, list) else [])]
        summary = row.diagnostics_summary if isinstance(row.diagnostics_summary, dict) else {}
        mapping_miss_count = max(0, int(summary.get('odds_team_mapping_not_found', 0))) + max(
            0,
            int(summary.get('odds_team_mapping_ambiguous', 0)),
        )
        market_unavailable_count = max(0, int(summary.get('odds_market_unavailable', 0)))
        bookmaker_empty_payload_count = max(0, int(summary.get('odds_bookmaker_empty_payload', 0)))
        provider_request_failure_count = max(0, int(summary.get('odds_provider_request_failures', 0)))
        rate_limited = max(0, int(summary.get('odds_rate_limited_runs', 0))) > 0 or any(
            'rate limit' in warning.lower() or 'http 429' in warning.lower() for warning in warnings
        )
        for competition_code in competitions:
            entry = index.setdefault(
                competition_code,
                {
                    'payload_degraded': False,
                    'mapping_miss_count': 0,
                    'provider_rate_limited': False,
                    'market_unavailable_count': 0,
                    'bookmaker_empty_payload_count': 0,
                    'provider_request_failure_count': 0,
                },
            )
            if any(
                'code=payload_incomplete' in warning and f'competition={competition_code}' in warning
                for warning in warnings
            ):
                entry['payload_degraded'] = True
            entry['mapping_miss_count'] = int(entry['mapping_miss_count']) + mapping_miss_count
            entry['market_unavailable_count'] = int(entry['market_unavailable_count']) + market_unavailable_count
            entry['bookmaker_empty_payload_count'] = (
                int(entry['bookmaker_empty_payload_count']) + bookmaker_empty_payload_count
            )
            entry['provider_request_failure_count'] = (
                int(entry['provider_request_failure_count']) + provider_request_failure_count
            )
            if rate_limited:
                entry['provider_rate_limited'] = True
    return index


@router.get('/drift-monitor', response_model=AdminDriftMonitorResponse)
def admin_drift_monitor(
    season: int = Query(default=_DEFAULT_SEASON, ge=2000, le=2100),
    competitions: list[CompetitionCode] = Query(default=[CompetitionCode.WC, CompetitionCode.PD, CompetitionCode.CL, CompetitionCode.EPL]),
    window_hours: int = Query(default=168, ge=24, le=24 * 90),
    db: Session = Depends(get_db),
) -> AdminDriftMonitorResponse:
    now_utc = datetime.now(timezone.utc)
    window_start = now_utc - timedelta(hours=window_hours)
    prev_window_start = window_start - timedelta(hours=window_hours)
    stale_cutoff = now_utc - timedelta(hours=24)
    refresh_jobs_summary = summarize_refresh_jobs_window(
        db,
        window_hours=window_hours,
        now_utc=now_utc,
    )
    drift_signal_index = _build_drift_signal_index(
        db,
        season=season,
        window_start=window_start,
    )

    configured_bookmakers = [
        token.strip().lower()
        for token in str(settings.ODDS_API_IO_BOOKMAKERS or '').split(',')
        if token.strip()
    ]
    bookmakers = sorted(set(configured_bookmakers + ['winamax_es']))
    items: list[AdminDriftCompetitionItem] = []

    for competition_code in competitions:
        competition = db.scalar(select(Competition).where(Competition.code == competition_code.value).limit(1))
        if competition is None:
            items.append(
                AdminDriftCompetitionItem(
                    competition=competition_code,
                    season=season,
                    status=VerificationStatus.FAIL,
                    reasons=['competition_not_found'],
                )
            )
            continue

        season_row = db.scalar(
            select(Season)
            .where(Season.competition_id == competition.id, Season.year_start == season)
            .limit(1)
        )
        if season_row is None:
            items.append(
                AdminDriftCompetitionItem(
                    competition=competition_code,
                    season=season,
                    status=VerificationStatus.FAIL,
                    reasons=['season_not_found'],
                )
            )
            continue

        base_filters = (
            Match.competition_id == competition.id,
            Match.season_id == season_row.id,
        )
        current_kickoff_filters = (
            *base_filters,
            Match.kickoff_utc >= window_start,
            Match.kickoff_utc <= now_utc,
        )
        previous_kickoff_filters = (
            *base_filters,
            Match.kickoff_utc >= prev_window_start,
            Match.kickoff_utc < window_start,
        )

        matches_in_window = int(
            db.scalar(
                select(func.count())
                .select_from(Match)
                .where(*current_kickoff_filters)
            )
            or 0
        )
        matches_with_odds = int(
            db.scalar(
                select(func.count(func.distinct(Match.id)))
                .select_from(Match)
                .join(OddsSnapshot, OddsSnapshot.match_id == Match.id)
                .where(
                    *base_filters,
                    Match.kickoff_utc >= window_start,
                    Match.kickoff_utc <= now_utc,
                    OddsSnapshot.captured_at >= window_start,
                )
            )
            or 0
        )
        previous_matches_with_odds = int(
            db.scalar(
                select(func.count(func.distinct(Match.id)))
                .select_from(Match)
                .join(OddsSnapshot, OddsSnapshot.match_id == Match.id)
                .where(
                    *base_filters,
                    Match.kickoff_utc >= prev_window_start,
                    Match.kickoff_utc < window_start,
                    OddsSnapshot.captured_at >= prev_window_start,
                    OddsSnapshot.captured_at < window_start,
                )
            )
            or 0
        )
        delta_matches_with_odds = matches_with_odds - previous_matches_with_odds
        delta_pct = (
            (float(delta_matches_with_odds) / float(previous_matches_with_odds))
            if previous_matches_with_odds > 0
            else 0.0
        )
        coverage_pct = safe_ratio(matches_with_odds, matches_in_window)
        drift_signals = drift_signal_index.get(
            competition_code.value,
            {
                'payload_degraded': False,
                'mapping_miss_count': 0,
                'provider_rate_limited': False,
                'market_unavailable_count': 0,
                'bookmaker_empty_payload_count': 0,
                'provider_request_failure_count': 0,
            },
        )
        competition_payload_degraded = bool(drift_signals['payload_degraded'])
        provider_rate_limited = bool(drift_signals['provider_rate_limited'])
        mapping_miss_count = max(0, int(drift_signals['mapping_miss_count']))
        market_unavailable_count = max(0, int(drift_signals['market_unavailable_count']))
        bookmaker_empty_payload_count = max(0, int(drift_signals['bookmaker_empty_payload_count']))
        provider_request_failure_count = max(0, int(drift_signals['provider_request_failure_count']))
        mapping_coverage_low = mapping_miss_count >= 2 and matches_in_window > 0 and coverage_pct < 0.45
        matches_present_but_no_odds = matches_in_window > 0 and matches_with_odds == 0
        coverage_degraded = market_unavailable_count > 0 or bookmaker_empty_payload_count > 0
        stale_scheduled_matches = int(
            db.scalar(
                select(func.count())
                .select_from(Match)
                .where(
                    *base_filters,
                    Match.status == MatchStatus.SCHEDULED,
                    Match.kickoff_utc < stale_cutoff,
                )
            )
            or 0
        )

        bookmaker_coverage: list[AdminDriftBookmakerItem] = []
        for bookmaker in bookmakers:
            if bookmaker == 'winamax_es':
                matches_by_book = int(
                    db.scalar(
                        select(func.count(func.distinct(OddsManual.match_id)))
                        .select_from(OddsManual)
                        .join(Match, Match.id == OddsManual.match_id)
                        .where(
                            *base_filters,
                            Match.kickoff_utc >= window_start,
                            Match.kickoff_utc <= now_utc,
                            OddsManual.bookmaker == bookmaker,
                            OddsManual.entered_at >= window_start,
                        )
                    )
                    or 0
                )
            else:
                matches_by_book = int(
                    db.scalar(
                        select(func.count(func.distinct(Match.id)))
                        .select_from(Match)
                        .join(OddsSnapshot, OddsSnapshot.match_id == Match.id)
                        .where(
                            *base_filters,
                            Match.kickoff_utc >= window_start,
                            Match.kickoff_utc <= now_utc,
                            OddsSnapshot.bookmaker == bookmaker,
                            OddsSnapshot.captured_at >= window_start,
                        )
                    )
                    or 0
                )
            bookmaker_coverage.append(
                AdminDriftBookmakerItem(
                    bookmaker=bookmaker,
                    matches_with_odds=matches_by_book,
                    coverage_pct=safe_ratio(matches_by_book, matches_in_window),
                )
            )

        status, reasons = compute_drift_status(
            matches_in_window=matches_in_window,
            matches_with_odds=matches_with_odds,
            coverage_pct=coverage_pct,
            previous_matches_with_odds=previous_matches_with_odds,
            delta_pct=delta_pct,
            refresh_partial_ratio=refresh_jobs_summary.partial_ratio,
            refresh_failed_ratio=refresh_jobs_summary.failed_ratio,
            stale_scheduled_matches=stale_scheduled_matches,
            competition_payload_degraded=competition_payload_degraded,
            mapping_coverage_low=mapping_coverage_low,
            provider_rate_limited=provider_rate_limited,
            matches_present_but_no_odds=matches_present_but_no_odds,
            market_unavailable_count=market_unavailable_count,
            bookmaker_empty_payload_count=bookmaker_empty_payload_count,
            provider_request_failure_count=provider_request_failure_count,
        )

        items.append(
            AdminDriftCompetitionItem(
                competition=competition_code,
                season=season,
                matches_in_window=matches_in_window,
                matches_with_odds=matches_with_odds,
                previous_matches_with_odds=previous_matches_with_odds,
                delta_matches_with_odds=delta_matches_with_odds,
                delta_pct=delta_pct,
                coverage_pct=coverage_pct,
                bookmaker_coverage=bookmaker_coverage,
                status=status,
                reasons=reasons,
                competition_payload_degraded=competition_payload_degraded,
                mapping_coverage_low=mapping_coverage_low,
                provider_rate_limited=provider_rate_limited,
                matches_present_but_no_odds=matches_present_but_no_odds,
                market_unavailable_count=market_unavailable_count,
                bookmaker_empty_payload_count=bookmaker_empty_payload_count,
                provider_request_failure_count=provider_request_failure_count,
                coverage_degraded=coverage_degraded,
            )
        )

    return AdminDriftMonitorResponse(
        generated_at=now_utc,
        season=season,
        competitions=competitions,
        window_hours=window_hours,
        refresh_jobs=refresh_jobs_summary,
        items=items,
    )


@router.get('/status', response_model=AdminStatusResponse)
def admin_status(db: Session = Depends(get_db)) -> AdminStatusResponse:
    football_rows = db.execute(
        select(Competition.code, func.max(Match.last_synced_at))
        .join(Match, Match.competition_id == Competition.id)
        .where(Match.source == FOOTBALL_DATA_SOURCE)
        .group_by(Competition.code)
    ).all()
    football_map = {row.code: row[1] for row in football_rows}

    odds_rows = db.execute(
        select(Competition.code, func.max(OddsSnapshot.captured_at))
        .join(Match, Match.id == OddsSnapshot.match_id)
        .join(Competition, Competition.id == Match.competition_id)
        .where(OddsSnapshot.source.in_(ODDS_SNAPSHOT_SOURCES))
        .group_by(Competition.code)
    ).all()
    odds_map = {row.code: row[1] for row in odds_rows}

    items = [
        SourceStatusItem(
            competition=code,
            football_data_last_sync=football_map.get(code.value),
            odds_api_last_snapshot=odds_map.get(code.value),
        )
        for code in CompetitionCode
    ]
    return AdminStatusResponse(items=items)


@router.get('/pipeline-verification', response_model=AdminPipelineVerificationResponse)
def admin_pipeline_verification(
    season: int = Query(default=_DEFAULT_SEASON, ge=2000, le=2100),
    competitions: list[CompetitionCode] = Query(default=[CompetitionCode.WC, CompetitionCode.PD, CompetitionCode.CL, CompetitionCode.EPL]),
    odds_lookback_hours: int = Query(default=48, ge=1, le=720),
    db: Session = Depends(get_db),
) -> AdminPipelineVerificationResponse:
    now_utc = datetime.now(timezone.utc)
    competition_codes = [code.value for code in competitions]
    lookback_since = now_utc - timedelta(hours=odds_lookback_hours)
    phases: list[AdminPipelineVerificationPhase] = []

    token_missing: list[str] = []
    token_details = {
        'football_data_token_configured': bool(settings.FOOTBALL_DATA_TOKEN),
        'odds_api_io_key_configured': bool(settings.ODDS_API_IO_KEY),
        'sportmonks_enabled': bool(settings.SPORTMONKS_ENABLED and settings.SPORTMONKS_XG_ENABLED),
        'sportmonks_api_token_configured': bool(settings.SPORTMONKS_API_TOKEN),
    }
    if not token_details['football_data_token_configured']:
        token_missing.append('FOOTBALL_DATA_TOKEN')
    if not token_details['odds_api_io_key_configured']:
        token_missing.append('ODDS_API_IO_KEY')
    if token_details['sportmonks_enabled'] and not token_details['sportmonks_api_token_configured']:
        token_missing.append('SPORTMONKS_API_TOKEN')

    config_status = VerificationStatus.PASS if not token_missing else VerificationStatus.FAIL
    config_summary = (
        'Configuración de credenciales correcta.'
        if not token_missing
        else f'Faltan credenciales: {", ".join(token_missing)}.'
    )
    config_recommendations = (
        [] if not token_missing else ['Configura los tokens faltantes en .env y reinicia `api`.']
    )
    phases.append(
        AdminPipelineVerificationPhase(
            key='config',
            label='Configuración',
            status=config_status,
            summary=config_summary,
            details=token_details,
            recommendations=config_recommendations,
        )
    )

    table_counts = {
        'competitions': int(db.scalar(select(func.count()).select_from(Competition)) or 0),
        'seasons': int(db.scalar(select(func.count()).select_from(Season)) or 0),
        'teams': int(db.scalar(select(func.count()).select_from(Team)) or 0),
        'matches': int(db.scalar(select(func.count()).select_from(Match)) or 0),
        'odds_snapshots': int(db.scalar(select(func.count()).select_from(OddsSnapshot)) or 0),
        'diagnostics_runs': int(db.scalar(select(func.count()).select_from(IngestDiagnosticsRun)) or 0),
    }
    storage_status = VerificationStatus.PASS
    storage_summary = 'Tablas principales con datos.'
    storage_recommendations: list[str] = []
    if table_counts['matches'] == 0:
        storage_status = VerificationStatus.FAIL
        storage_summary = 'No hay partidos cargados en base de datos.'
        storage_recommendations.append(
            'Ejecuta refresh de partidos (`refresh_matches=true`) para poblar la base.'
        )
    elif table_counts['odds_snapshots'] == 0:
        storage_status = VerificationStatus.WARN
        storage_summary = 'Hay partidos cargados, pero no hay snapshots de odds.'
        storage_recommendations.append(
            'Ejecuta refresh de odds (`refresh_odds=true`) para cargar cuotas.'
        )
    phases.append(
        AdminPipelineVerificationPhase(
            key='storage',
            label='Base de Datos',
            status=storage_status,
            summary=storage_summary,
            details=table_counts,
            recommendations=storage_recommendations,
        )
    )

    match_rows = db.execute(
        select(
            Competition.code.label('competition_code'),
            func.count(Match.id).label('total_matches'),
            func.sum(case((Match.status == MatchStatus.FINISHED, 1), else_=0)).label('finished_matches'),
            func.sum(case((Match.status == MatchStatus.SCHEDULED, 1), else_=0)).label('scheduled_matches'),
            func.max(Match.last_synced_at).label('last_match_sync'),
        )
        .select_from(Competition)
        .join(Match, Match.competition_id == Competition.id)
        .join(Season, Season.id == Match.season_id)
        .where(
            Competition.code.in_(competition_codes),
            Season.year_start == season,
        )
        .group_by(Competition.code)
    ).all()
    match_stats: dict[str, dict[str, object]] = {
        code: {
            'total_matches': 0,
            'finished_matches': 0,
            'scheduled_matches': 0,
            'last_match_sync': None,
        }
        for code in competition_codes
    }
    for row in match_rows:
        match_stats[row.competition_code] = {
            'total_matches': int(row.total_matches or 0),
            'finished_matches': int(row.finished_matches or 0),
            'scheduled_matches': int(row.scheduled_matches or 0),
            'last_match_sync': row.last_match_sync,
        }
    total_matches = sum(int(stats['total_matches']) for stats in match_stats.values())
    missing_match_competitions = [code for code, stats in match_stats.items() if int(stats['total_matches']) == 0]
    matches_status = VerificationStatus.PASS
    matches_summary = f'Partidos cargados para temporada {season}: {total_matches}.'
    matches_recommendations: list[str] = []
    if total_matches == 0:
        matches_status = VerificationStatus.FAIL
        matches_summary = f'No hay partidos cargados para temporada {season}.'
        matches_recommendations.append(
            'Lanza refresh de partidos para PD/CL en la temporada seleccionada.'
        )
    elif missing_match_competitions:
        matches_status = VerificationStatus.WARN
        matches_summary = (
            f'Faltan partidos en competiciones: {", ".join(missing_match_competitions)}.'
        )
        matches_recommendations.append(
            'Revisa warnings del refresh para esas competiciones (403, payload incompleto, etc.).'
        )
    phases.append(
        AdminPipelineVerificationPhase(
            key='matches',
            label='Partidos',
            status=matches_status,
            summary=matches_summary,
            details={
                'season': season,
                'competition_stats': match_stats,
            },
            recommendations=matches_recommendations,
        )
    )

    odds_rows = db.execute(
        select(
            Competition.code.label('competition_code'),
            func.count(OddsSnapshot.id).label('total_odds_rows'),
            func.sum(case((OddsSnapshot.captured_at >= lookback_since, 1), else_=0)).label('recent_odds_rows'),
            func.max(OddsSnapshot.captured_at).label('last_odds_snapshot'),
        )
        .select_from(Competition)
        .join(Match, Match.competition_id == Competition.id)
        .join(OddsSnapshot, OddsSnapshot.match_id == Match.id)
        .where(
            Competition.code.in_(competition_codes),
            OddsSnapshot.source.in_(ODDS_SNAPSHOT_SOURCES),
        )
        .group_by(Competition.code)
    ).all()
    odds_stats: dict[str, dict[str, object]] = {
        code: {
            'total_odds_rows': 0,
            'recent_odds_rows': 0,
            'last_odds_snapshot': None,
        }
        for code in competition_codes
    }
    for row in odds_rows:
        odds_stats[row.competition_code] = {
            'total_odds_rows': int(row.total_odds_rows or 0),
            'recent_odds_rows': int(row.recent_odds_rows or 0),
            'last_odds_snapshot': row.last_odds_snapshot,
        }

    recent_bookmaker_rows = db.execute(
        select(
            OddsSnapshot.bookmaker.label('bookmaker'),
            func.count(OddsSnapshot.id).label('rows_count'),
        )
        .select_from(OddsSnapshot)
        .join(Match, Match.id == OddsSnapshot.match_id)
        .join(Competition, Competition.id == Match.competition_id)
        .where(
            Competition.code.in_(competition_codes),
            OddsSnapshot.source.in_(ODDS_SNAPSHOT_SOURCES),
            OddsSnapshot.captured_at >= lookback_since,
        )
        .group_by(OddsSnapshot.bookmaker)
        .order_by(func.count(OddsSnapshot.id).desc())
    ).all()
    recent_market_rows = db.execute(
        select(
            OddsSnapshot.market_key.label('market_key'),
            func.count(OddsSnapshot.id).label('rows_count'),
        )
        .select_from(OddsSnapshot)
        .join(Match, Match.id == OddsSnapshot.match_id)
        .join(Competition, Competition.id == Match.competition_id)
        .where(
            Competition.code.in_(competition_codes),
            OddsSnapshot.source.in_(ODDS_SNAPSHOT_SOURCES),
            OddsSnapshot.captured_at >= lookback_since,
        )
        .group_by(OddsSnapshot.market_key)
        .order_by(func.count(OddsSnapshot.id).desc())
    ).all()
    recent_bookmakers = {row.bookmaker: int(row.rows_count or 0) for row in recent_bookmaker_rows}
    recent_markets = {row.market_key: int(row.rows_count or 0) for row in recent_market_rows}

    total_recent_odds = sum(int(stats['recent_odds_rows']) for stats in odds_stats.values())
    match_competitions = [code for code, stats in match_stats.items() if int(stats['total_matches']) > 0]
    missing_odds_competitions = [
        code
        for code in match_competitions
        if int(odds_stats.get(code, {}).get('recent_odds_rows', 0)) == 0
    ]
    odds_status = VerificationStatus.PASS
    odds_summary = (
        f'Odds recientes ({odds_lookback_hours}h): {total_recent_odds} filas.'
    )
    odds_recommendations: list[str] = []
    if not match_competitions:
        odds_status = VerificationStatus.WARN
        odds_summary = 'Sin partidos cargados; no se puede validar fase de odds.'
        odds_recommendations.append(
            'Primero carga partidos y después ejecuta refresh de odds.'
        )
    elif total_recent_odds == 0:
        odds_status = VerificationStatus.FAIL
        odds_summary = f'No hay odds recientes en las últimas {odds_lookback_hours}h.'
        odds_recommendations.append(
            'Lanza refresh de odds y revisa diagnóstico de descartes/rate-limit.'
        )
    elif missing_odds_competitions:
        odds_status = VerificationStatus.WARN
        odds_summary = f'Competencias sin odds recientes: {", ".join(missing_odds_competitions)}.'
        odds_recommendations.append(
            'Revisa mapeo de equipos y disponibilidad de mercados por competición.'
        )
    phases.append(
        AdminPipelineVerificationPhase(
            key='odds',
            label='Odds',
            status=odds_status,
            summary=odds_summary,
            details={
                'lookback_hours': odds_lookback_hours,
                'competition_stats': odds_stats,
                'recent_bookmakers': recent_bookmakers,
                'recent_markets': recent_markets,
            },
            recommendations=odds_recommendations,
        )
    )

    xg_rows = db.execute(
        select(
            Competition.code.label('competition_code'),
            func.sum(case((Match.status == MatchStatus.FINISHED, 1), else_=0)).label('finished_matches'),
            func.sum(
                case(
                    (
                        and_(
                            Match.status == MatchStatus.FINISHED,
                            Match.home_xg.is_not(None),
                            Match.away_xg.is_not(None),
                        ),
                        1,
                    ),
                    else_=0,
                )
            ).label('finished_matches_with_xg'),
        )
        .select_from(Competition)
        .join(Match, Match.competition_id == Competition.id)
        .join(Season, Season.id == Match.season_id)
        .where(
            Competition.code.in_(competition_codes),
            Season.year_start == season,
        )
        .group_by(Competition.code)
    ).all()
    xg_stats: dict[str, dict[str, object]] = {
        code: {
            'finished_matches': 0,
            'finished_matches_with_xg': 0,
            'coverage_ratio': 0.0,
        }
        for code in competition_codes
    }
    for row in xg_rows:
        finished = int(row.finished_matches or 0)
        with_xg = int(row.finished_matches_with_xg or 0)
        coverage = (with_xg / finished) if finished > 0 else 0.0
        xg_stats[row.competition_code] = {
            'finished_matches': finished,
            'finished_matches_with_xg': with_xg,
            'coverage_ratio': round(coverage, 4),
        }
    finished_total = sum(int(stats['finished_matches']) for stats in xg_stats.values())
    finished_with_xg_total = sum(int(stats['finished_matches_with_xg']) for stats in xg_stats.values())
    coverage_ratio_total = (finished_with_xg_total / finished_total) if finished_total > 0 else 0.0
    xg_status = VerificationStatus.PASS
    xg_summary = f'Cobertura xG en partidos finalizados: {coverage_ratio_total:.1%}.'
    xg_recommendations: list[str] = []
    if finished_total == 0:
        xg_status = VerificationStatus.WARN
        xg_summary = 'No hay partidos finalizados para evaluar cobertura xG.'
    elif finished_with_xg_total == 0:
        xg_status = VerificationStatus.FAIL
        xg_summary = 'Hay partidos finalizados pero ninguno tiene xG completo.'
        xg_recommendations.append(
            'Revisa mapeos de equipos y fuentes xG (Understat/Sportmonks).'
        )
    elif coverage_ratio_total < 0.35:
        xg_status = VerificationStatus.WARN
        xg_summary = f'Cobertura xG baja ({coverage_ratio_total:.1%}).'
        xg_recommendations.append(
            'Mejora team-map y verifica league IDs/fuentes para aumentar cobertura.'
        )
    phases.append(
        AdminPipelineVerificationPhase(
            key='xg',
            label='xG',
            status=xg_status,
            summary=xg_summary,
            details={
                'competition_stats': xg_stats,
                'total_finished_matches': finished_total,
                'total_finished_matches_with_xg': finished_with_xg_total,
                'coverage_ratio_total': round(coverage_ratio_total, 4),
            },
            recommendations=xg_recommendations,
        )
    )

    latest_run = db.scalar(select(IngestDiagnosticsRun).order_by(IngestDiagnosticsRun.created_at.desc()).limit(1))
    ingest_status = VerificationStatus.PASS
    ingest_summary = 'Última corrida de ingestión sin alertas críticas.'
    ingest_details: dict[str, object] = {}
    ingest_recommendations: list[str] = []
    if latest_run is None:
        ingest_status = VerificationStatus.WARN
        ingest_summary = 'No hay corridas persistidas en `ingest_diagnostics_runs`.'
        ingest_recommendations.append(
            'Activa `persist_diagnostics=true` en refresh para tener trazabilidad histórica.'
        )
    else:
        ingest_details = {
            'run_id': latest_run.id,
            'created_at': latest_run.created_at,
            'refreshed_at': latest_run.refreshed_at,
            'season': latest_run.season,
            'competitions': latest_run.competitions if isinstance(latest_run.competitions, list) else [],
            'refresh_matches': bool(latest_run.refresh_matches),
            'refresh_odds': bool(latest_run.refresh_odds),
            'matches_upserted_total': int(latest_run.matches_upserted_total or 0),
            'odds_snapshots_inserted_total': int(latest_run.odds_snapshots_inserted_total or 0),
            'odds_discard_total': int(latest_run.odds_discard_total or 0),
            'odds_rate_limited_runs': int(latest_run.odds_rate_limited_runs or 0),
            'odds_discard_no_odds_payload': int(latest_run.diagnostics_summary.get('odds_discard_no_odds_payload', 0))
            if isinstance(latest_run.diagnostics_summary, dict)
            else 0,
            'odds_market_unavailable_count': int(latest_run.diagnostics_summary.get('odds_market_unavailable', 0))
            if isinstance(latest_run.diagnostics_summary, dict)
            else 0,
            'odds_bookmaker_empty_payload_count': int(
                latest_run.diagnostics_summary.get('odds_bookmaker_empty_payload', 0)
            )
            if isinstance(latest_run.diagnostics_summary, dict)
            else 0,
            'odds_provider_request_failure_count': int(
                latest_run.diagnostics_summary.get('odds_provider_request_failures', 0)
            )
            if isinstance(latest_run.diagnostics_summary, dict)
            else 0,
            'odds_events_partial_insertion_count': int(
                latest_run.diagnostics_summary.get('odds_events_partial_insertion', 0)
            )
            if isinstance(latest_run.diagnostics_summary, dict)
            else 0,
            'odds_competitions_polled': int(latest_run.diagnostics_summary.get('odds_competitions_polled', 0))
            if isinstance(latest_run.diagnostics_summary, dict)
            else 0,
            'odds_event_budget_applied': int(latest_run.diagnostics_summary.get('odds_event_budget_applied', 0))
            if isinstance(latest_run.diagnostics_summary, dict)
            else 0,
            'odds_events_deferred_budget': int(latest_run.diagnostics_summary.get('odds_events_deferred_budget', 0))
            if isinstance(latest_run.diagnostics_summary, dict)
            else 0,
            'warnings_count': len(latest_run.warnings) if isinstance(latest_run.warnings, list) else 0,
            'warnings_preview': (
                [str(item) for item in latest_run.warnings[:5]]
                if isinstance(latest_run.warnings, list)
                else []
            ),
        }
        ingest_status = VerificationStatus.PASS
        odds_coverage_degraded = (
            int(ingest_details['odds_market_unavailable_count']) > 0
            or int(ingest_details['odds_bookmaker_empty_payload_count']) > 0
        )
        if int(ingest_details['odds_rate_limited_runs']) > 0:
            ingest_status = merge_verification_status(ingest_status, VerificationStatus.WARN)
            ingest_recommendations.append('Reduce frecuencia o volumen de refresh de odds para evitar 429.')
        if bool(ingest_details['refresh_odds']) and int(ingest_details['odds_snapshots_inserted_total']) == 0:
            ingest_status = merge_verification_status(ingest_status, VerificationStatus.WARN)
            if odds_coverage_degraded and int(ingest_details['odds_provider_request_failure_count']) == 0:
                ingest_recommendations.append(
                    'Última corrida no insertó odds útiles: el provider respondió sin líneas o con mercados no disponibles.'
                )
            else:
                ingest_recommendations.append('Última corrida no insertó odds: revisa payload/descartes y mapeo.')
        if int(ingest_details['warnings_count']) > 0:
            ingest_status = merge_verification_status(ingest_status, VerificationStatus.WARN)
        latest_refreshed_at = latest_run.refreshed_at or latest_run.created_at
        if latest_refreshed_at <= now_utc - timedelta(hours=odds_lookback_hours):
            ingest_status = merge_verification_status(ingest_status, VerificationStatus.WARN)
            ingest_recommendations.append(
                'La última corrida persistida está stale: revisa scheduler/worker y el estado de refresh-jobs.'
            )
        ingest_summary = (
            f'Última corrida #{ingest_details["run_id"]}: '
            f'{ingest_details["matches_upserted_total"]} matches, '
            f'{ingest_details["odds_snapshots_inserted_total"]} odds snapshots.'
        )
    phases.append(
        AdminPipelineVerificationPhase(
            key='latest_ingest',
            label='Última Ingesta',
            status=ingest_status,
            summary=ingest_summary,
            details=ingest_details,
            recommendations=ingest_recommendations,
        )
    )

    overall_status = VerificationStatus.PASS
    for phase in phases:
        overall_status = merge_verification_status(overall_status, phase.status)

    return AdminPipelineVerificationResponse(
        generated_at=now_utc,
        season=season,
        competitions=competitions,
        odds_lookback_hours=odds_lookback_hours,
        overall_status=overall_status,
        phases=phases,
    )


@router.get('/ops-gate', response_model=AdminOpsGateResponse)
def admin_ops_gate(
    season: int = Query(default=_DEFAULT_SEASON, ge=2000, le=2100),
    competitions: list[CompetitionCode] = Query(default=[CompetitionCode.WC, CompetitionCode.PD, CompetitionCode.CL, CompetitionCode.EPL]),
    odds_lookback_hours: int = Query(default=48, ge=1, le=720),
    upcoming_window_days: int = Query(default=7, ge=1, le=60),
    drift_window_hours: int = Query(default=168, ge=24, le=24 * 90),
    db: Session = Depends(get_db),
) -> AdminOpsGateResponse:
    generated_at = datetime.now(timezone.utc)
    pipeline = admin_pipeline_verification(
        season=season,
        competitions=competitions,
        odds_lookback_hours=odds_lookback_hours,
        db=db,
    )
    data_health = admin_data_health(
        season=season,
        competitions=competitions,
        odds_lookback_hours=odds_lookback_hours,
        upcoming_window_days=upcoming_window_days,
        db=db,
    )
    drift = admin_drift_monitor(
        season=season,
        competitions=competitions,
        window_hours=drift_window_hours,
        db=db,
    )

    data_health_statuses = {
        item.competition.value: item.health_status
        for item in data_health.items
    }
    drift_statuses = {
        item.competition.value: item.status
        for item in drift.items
    }
    overall_status, reasons, recommendations = compute_ops_gate_status(
        pipeline_status=pipeline.overall_status,
        data_health_statuses=data_health_statuses,
        drift_statuses=drift_statuses,
    )

    pipeline_non_pass = [f'{phase.key}:{phase.status.value}' for phase in pipeline.phases if phase.status != VerificationStatus.PASS]
    data_health_non_pass = [
        f'{item.competition.value}:{item.health_status.value}'
        for item in data_health.items
        if item.health_status != VerificationStatus.PASS
    ]
    drift_non_pass = [
        f'{item.competition.value}:{item.status.value}'
        for item in drift.items
        if item.status != VerificationStatus.PASS
    ]

    checks = [
        AdminOpsGateCheck(
            key='pipeline',
            status=pipeline.overall_status,
            summary=f'overall={pipeline.overall_status.value} · phases={len(pipeline.phases)}',
            reasons=pipeline_non_pass,
        ),
        AdminOpsGateCheck(
            key='data_health',
            status=merge_verification_status(*data_health_statuses.values()),
            summary=(
                f'warn={sum(1 for status in data_health_statuses.values() if status == VerificationStatus.WARN)} · '
                f'fail={sum(1 for status in data_health_statuses.values() if status == VerificationStatus.FAIL)}'
            ),
            reasons=data_health_non_pass,
        ),
        AdminOpsGateCheck(
            key='drift',
            status=merge_verification_status(*drift_statuses.values()),
            summary=(
                f'warn={sum(1 for status in drift_statuses.values() if status == VerificationStatus.WARN)} · '
                f'fail={sum(1 for status in drift_statuses.values() if status == VerificationStatus.FAIL)} · '
                f'partial_ratio={drift.refresh_jobs.partial_ratio:.2f} · '
                f'failed_ratio={drift.refresh_jobs.failed_ratio:.2f}'
            ),
            reasons=drift_non_pass,
        ),
    ]

    return AdminOpsGateResponse(
        generated_at=generated_at,
        season=season,
        competitions=competitions,
        odds_lookback_hours=odds_lookback_hours,
        upcoming_window_days=upcoming_window_days,
        drift_window_hours=drift_window_hours,
        overall_status=overall_status,
        reasons=reasons,
        checks=checks,
        recommendations=recommendations,
    )


@router.get('/odds-mapping-debug', response_model=AdminOddsMappingDebugResponse, responses=_error_responses(400, 502))
def admin_odds_mapping_debug(
    season: int = Query(default=_DEFAULT_SEASON, ge=2000, le=2100),
    competitions: list[CompetitionCode] = Query(default=[CompetitionCode.WC, CompetitionCode.PD, CompetitionCode.CL, CompetitionCode.EPL]),
    window_days: int = Query(default=7, ge=1, le=30),
    events_limit: int = Query(default=1000, ge=50, le=2000),
    issues_limit: int = Query(default=25, ge=1, le=100),
    match_link_samples: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    ingest_service: IngestService = Depends(get_ingest_service),
) -> AdminOddsMappingDebugResponse:
    try:
        return build_admin_odds_mapping_debug_response(
            db=db,
            ingest_service=ingest_service,
            season=season,
            competitions=competitions,
            window_days=window_days,
            events_limit=events_limit,
            issues_limit=issues_limit,
            match_link_samples=match_link_samples,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except httpx.HTTPStatusError as exc:
        status = exc.response.status_code if exc.response is not None else 502
        raise HTTPException(status_code=502, detail=f'Odds provider error while loading debug events (HTTP {status}).') from exc
    except httpx.RequestError as exc:
        raise HTTPException(status_code=502, detail=f'Odds provider request error: {exc.__class__.__name__}.') from exc


@router.get('/unmapped-teams', response_model=AdminUnmappedTeamsResponse)
def admin_unmapped_teams(
    lookback_days: int = Query(default=14, ge=1, le=90),
    db: Session = Depends(get_db),
) -> AdminUnmappedTeamsResponse:
    rows = db.execute(
        text(
            """
            with warning_rows as (
              select
                rj.id as refresh_job_id,
                rj.created_at at time zone 'utc' as created_at_utc,
                jsonb_array_elements_text(coalesce(rj.response_payload->'warnings', '[]'::jsonb)) as warning
              from refresh_jobs rj
              where rj.created_at >= now() - make_interval(days => :lookback_days)
            ),
            team_payload as (
              select
                refresh_job_id,
                created_at_utc,
                split_part(warning, 'teams=', 2) as teams_csv
              from warning_rows
              where warning like '%code=team_mapping_miss%teams=%'
            ),
            exploded as (
              select
                trim(team_name) as source_team_name,
                created_at_utc
              from team_payload,
                   unnest(string_to_array(teams_csv, ',')) as team_name
              where trim(team_name) <> ''
            )
            select
              exploded.source_team_name,
              count(*)::int as occurrences,
              max(exploded.created_at_utc) as last_seen_at,
              tm.team_id as mapped_team_id,
              t.official_name as mapped_team_name
            from exploded
            left join team_map tm
              on tm.source = 'odds-api'
             and lower(tm.source_name) = lower(exploded.source_team_name)
            left join teams t
              on t.id = tm.team_id
            group by exploded.source_team_name, tm.team_id, t.official_name
            order by occurrences desc, exploded.source_team_name asc
            """
        ),
        {'lookback_days': lookback_days},
    ).all()

    return AdminUnmappedTeamsResponse(
        generated_at=datetime.now(timezone.utc),
        lookback_days=lookback_days,
        items=[
            AdminUnmappedTeamItem(
                source_team_name=str(row.source_team_name),
                occurrences=int(row.occurrences),
                last_seen_at=row.last_seen_at,
                mapped_team_id=int(row.mapped_team_id) if row.mapped_team_id is not None else None,
                mapped_team_name=str(row.mapped_team_name) if row.mapped_team_name is not None else None,
            )
            for row in rows
        ],
    )


@router.get('/market-catalog', response_model=AdminMarketCatalogResponse)
def admin_market_catalog(
    include_experimental: bool = Query(default=True),
    db: Session = Depends(get_db),
) -> AdminMarketCatalogResponse:
    readiness_evidence = collect_market_readiness_evidence(db)
    payload = build_market_catalog(
        settings=settings,
        include_experimental=include_experimental,
        readiness_evidence=readiness_evidence,
    )
    return AdminMarketCatalogResponse(**payload)


@router.get('/ingest-diagnostics-catalog', response_model=IngestDiagnosticsCatalogResponse, responses=_error_responses(400))
def admin_ingest_diagnostics_catalog(
    diagnostics_version: str = Query(default=DIAGNOSTICS_VERSION, min_length=1, max_length=32),
) -> IngestDiagnosticsCatalogResponse:
    try:
        catalog = build_diagnostics_catalog(diagnostics_version)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    stable_summary_keys = catalog.get('stable_summary_keys')
    raw_patterns = catalog.get('raw_dynamic_key_patterns')
    return IngestDiagnosticsCatalogResponse(
        diagnostics_version=str(catalog.get('diagnostics_version', DIAGNOSTICS_VERSION)),
        stable_summary_keys=stable_summary_keys if isinstance(stable_summary_keys, list) else [],
        raw_dynamic_key_patterns=raw_patterns if isinstance(raw_patterns, list) else [],
    )


@router.get('/evaluation-reports', response_model=AdminEvaluationReportsResponse)
def admin_evaluation_reports(
    limit: int = Query(default=20, ge=1, le=100),
    report_type: str = Query(default='structure_penalty_eval', min_length=1, max_length=64),
    db: Session = Depends(get_db),
) -> AdminEvaluationReportsResponse:
    return list_evaluation_report_summaries(
        db,
        limit=limit,
        report_type=report_type,
    )


@router.post(
    '/evaluation-reports/purge',
    response_model=AdminEvaluationReportsPurgeResponse,
    responses=_error_responses(400),
)
def admin_purge_evaluation_reports(
    retention_days: int = Query(default=settings.EVALUATION_REPORTS_RETENTION_DAYS, ge=1, le=3650),
    report_type: str | None = Query(default=None, min_length=1, max_length=64),
    dry_run: bool = Query(default=True),
    db: Session = Depends(get_db),
) -> AdminEvaluationReportsPurgeResponse:
    try:
        result = purge_evaluation_reports(
            db,
            retention_days=retention_days,
            report_type=report_type,
            dry_run=dry_run,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if not result.dry_run and result.deleted_rows > 0:
        db.commit()

    logger.info(
        'admin_purge_evaluation_reports retention_days=%s report_type=%s dry_run=%s matched_rows=%s deleted_rows=%s',
        result.retention_days,
        result.report_type,
        result.dry_run,
        result.matched_rows,
        result.deleted_rows,
    )
    return AdminEvaluationReportsPurgeResponse(
        retention_days=result.retention_days,
        cutoff_utc=result.cutoff_utc,
        report_type=result.report_type,
        dry_run=result.dry_run,
        matched_rows=result.matched_rows,
        deleted_rows=result.deleted_rows,
    )


@router.get(
    '/evaluation-reports/{report_id}',
    response_model=AdminEvaluationReportDetailResponse,
    responses=_error_responses(404),
)
def admin_evaluation_report_detail(report_id: int, db: Session = Depends(get_db)) -> AdminEvaluationReportDetailResponse:
    response = get_evaluation_report_detail(db, report_id=report_id)
    if response is None:
        raise HTTPException(status_code=404, detail='Evaluation report not found.')
    return response


@router.get('/ingest-diagnostics-runs', response_model=AdminIngestDiagnosticsRunsResponse)
def admin_ingest_diagnostics_runs(
    limit: int = Query(default=20, ge=1, le=100),
    diagnostics_version: str | None = Query(default=None, min_length=1, max_length=32),
    db: Session = Depends(get_db),
) -> AdminIngestDiagnosticsRunsResponse:
    return list_ingest_diagnostics_runs(
        db,
        limit=limit,
        diagnostics_version=diagnostics_version,
    )


@router.post(
    '/ingest-diagnostics-runs/purge',
    response_model=AdminIngestDiagnosticsPurgeResponse,
    responses=_error_responses(400),
)
def admin_purge_ingest_diagnostics_runs(
    retention_days: int = Query(default=settings.INGEST_DIAGNOSTICS_RETENTION_DAYS, ge=1, le=3650),
    diagnostics_version: str | None = Query(default=None, min_length=1, max_length=32),
    dry_run: bool = Query(default=True),
    db: Session = Depends(get_db),
) -> AdminIngestDiagnosticsPurgeResponse:
    try:
        result = purge_ingest_diagnostics_runs(
            db,
            retention_days=retention_days,
            diagnostics_version=diagnostics_version,
            dry_run=dry_run,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if not result.dry_run and result.deleted_rows > 0:
        db.commit()

    logger.info(
        'admin_purge_ingest_diagnostics_runs retention_days=%s diagnostics_version=%s dry_run=%s matched_rows=%s deleted_rows=%s',
        result.retention_days,
        result.diagnostics_version,
        result.dry_run,
        result.matched_rows,
        result.deleted_rows,
    )
    return AdminIngestDiagnosticsPurgeResponse(
        retention_days=result.retention_days,
        cutoff_utc=result.cutoff_utc,
        diagnostics_version=result.diagnostics_version,
        dry_run=result.dry_run,
        matched_rows=result.matched_rows,
        deleted_rows=result.deleted_rows,
    )


@router.get(
    '/ingest-diagnostics-runs/{run_id}',
    response_model=AdminIngestDiagnosticsRunDetailResponse,
    responses=_error_responses(404),
)
def admin_ingest_diagnostics_run_detail(
    run_id: int,
    db: Session = Depends(get_db),
) -> AdminIngestDiagnosticsRunDetailResponse:
    response = get_ingest_diagnostics_run_detail(db, run_id=run_id)
    if response is None:
        raise HTTPException(status_code=404, detail='Ingest diagnostics run not found.')
    return response

# ---------------------------------------------------------------------------
# Access allowlist
# ---------------------------------------------------------------------------

@router.get('/access-allowlist', response_model=AdminAllowlistResponse)
def admin_access_allowlist(db: Session = Depends(get_db)) -> AdminAllowlistResponse:
    return list_admin_allowlist(db, settings)


@router.post('/access-allowlist', response_model=AdminAllowlistItem, responses=_error_responses(400))
def admin_upsert_access_allowlist(
    payload: AdminAllowlistUpsertRequest,
    db: Session = Depends(get_db),
) -> AdminAllowlistItem:
    try:
        return upsert_admin_allowlist_entry(
            db,
            settings,
            email=payload.email,
            role=payload.role,
            active=payload.active,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get('/scheduler-status', response_model=SchedulerStatusResponse, responses=_error_responses(503))
def scheduler_status(request: Request, _: None = Depends(verify_admin)):
    try:
        return get_scheduler_status(request)
    except AdminRuntimeUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post('/scheduler/start', response_model=SchedulerStatusResponse, responses=_error_responses(503))
def scheduler_start(request: Request, _: None = Depends(verify_admin)):
    try:
        return start_scheduler(request)
    except AdminRuntimeUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post('/scheduler/stop', response_model=SchedulerStatusResponse, responses=_error_responses(503))
def scheduler_stop(request: Request, _: None = Depends(verify_admin)):
    try:
        return stop_scheduler(request)
    except AdminRuntimeUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
