"""Persistence helpers for ingest diagnostics observability snapshots."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Mapping

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.models import IngestDiagnosticsRun
from app.schemas import (
    AdminIngestDiagnosticsRunDetailResponse,
    AdminIngestDiagnosticsRunsResponse,
    IngestDiagnosticsRunSummary,
    VerificationStatus,
)

_STATUS_ORDER: dict[VerificationStatus, int] = {
    VerificationStatus.PASS: 0,
    VerificationStatus.WARN: 1,
    VerificationStatus.FAIL: 2,
}
_DRIFT_COVERAGE_FAIL_THRESHOLD = 0.20
_DRIFT_COVERAGE_WARN_THRESHOLD = 0.45
_DRIFT_DELTA_FAIL_THRESHOLD = -0.40
_DRIFT_DELTA_WARN_THRESHOLD = -0.20
_DRIFT_PARTIAL_FAIL_THRESHOLD = 0.60
_DRIFT_PARTIAL_WARN_THRESHOLD = 0.30
_DRIFT_FAILED_FAIL_THRESHOLD = 0.25
_NON_BLOCKING_GATE_COMPETITIONS = {'CL'}


@dataclass(slots=True)
class IngestDiagnosticsRunSnapshot:
    refreshed_at: datetime
    season: int
    competitions: list[str]
    markets: list[str]
    refresh_matches: bool
    refresh_odds: bool
    warnings: list[str]
    diagnostics_version: str
    diagnostics_summary: dict[str, int]
    diagnostics_payload: dict[str, dict[str, int]]
    matches_upserted_total: int
    odds_snapshots_inserted_total: int
    odds_discard_total: int
    odds_rate_limited_runs: int


@dataclass(slots=True)
class IngestDiagnosticsPurgeResult:
    retention_days: int
    cutoff_utc: datetime
    diagnostics_version: str | None
    dry_run: bool
    matched_rows: int
    deleted_rows: int


def build_ingest_diagnostics_snapshot(
    *,
    refreshed_at: datetime | None,
    season: int,
    competitions: list[str],
    markets: list[str],
    refresh_matches: bool,
    refresh_odds: bool,
    warnings: list[str],
    diagnostics_version: str,
    diagnostics_summary: Mapping[str, Any],
    diagnostics_payload: Mapping[str, Any],
) -> IngestDiagnosticsRunSnapshot:
    """Normalize refresh diagnostics metadata and derive quick summary fields."""
    refreshed = refreshed_at.astimezone(timezone.utc) if refreshed_at is not None else datetime.now(timezone.utc)
    clean_summary = _coerce_int_dict(diagnostics_summary)
    clean_diagnostics = _coerce_nested_int_dict(diagnostics_payload)

    return IngestDiagnosticsRunSnapshot(
        refreshed_at=refreshed,
        season=max(2000, int(season)),
        competitions=_coerce_str_list(competitions),
        markets=_coerce_str_list(markets),
        refresh_matches=bool(refresh_matches),
        refresh_odds=bool(refresh_odds),
        warnings=_coerce_str_list(warnings),
        diagnostics_version=(diagnostics_version or 'v1').strip() or 'v1',
        diagnostics_summary=clean_summary,
        diagnostics_payload=clean_diagnostics,
        matches_upserted_total=max(0, int(clean_summary.get('football_matches_upserted', 0))),
        odds_snapshots_inserted_total=max(0, int(clean_summary.get('odds_snapshots_inserted', 0))),
        odds_discard_total=max(0, int(clean_summary.get('odds_discard_total', 0))),
        odds_rate_limited_runs=max(0, int(clean_summary.get('odds_rate_limited_runs', 0))),
    )


def save_ingest_diagnostics_snapshot(
    db: Session,
    *,
    refreshed_at: datetime | None,
    season: int,
    competitions: list[str],
    markets: list[str],
    refresh_matches: bool,
    refresh_odds: bool,
    warnings: list[str],
    diagnostics_version: str,
    diagnostics_summary: Mapping[str, Any],
    diagnostics_payload: Mapping[str, Any],
) -> IngestDiagnosticsRun:
    """Persist one refresh diagnostics run in the observability history table."""
    snapshot = build_ingest_diagnostics_snapshot(
        refreshed_at=refreshed_at,
        season=season,
        competitions=competitions,
        markets=markets,
        refresh_matches=refresh_matches,
        refresh_odds=refresh_odds,
        warnings=warnings,
        diagnostics_version=diagnostics_version,
        diagnostics_summary=diagnostics_summary,
        diagnostics_payload=diagnostics_payload,
    )
    row = IngestDiagnosticsRun(
        refreshed_at=snapshot.refreshed_at,
        season=snapshot.season,
        competitions=snapshot.competitions,
        markets=snapshot.markets,
        refresh_matches=snapshot.refresh_matches,
        refresh_odds=snapshot.refresh_odds,
        warnings=snapshot.warnings,
        diagnostics_version=snapshot.diagnostics_version,
        diagnostics_summary=snapshot.diagnostics_summary,
        diagnostics_payload=snapshot.diagnostics_payload,
        matches_upserted_total=snapshot.matches_upserted_total,
        odds_snapshots_inserted_total=snapshot.odds_snapshots_inserted_total,
        odds_discard_total=snapshot.odds_discard_total,
        odds_rate_limited_runs=snapshot.odds_rate_limited_runs,
    )
    db.add(row)
    db.flush()
    return row


def purge_ingest_diagnostics_runs(
    db: Session,
    *,
    retention_days: int,
    diagnostics_version: str | None = None,
    dry_run: bool = False,
    now_utc: datetime | None = None,
) -> IngestDiagnosticsPurgeResult:
    """Delete historical diagnostics runs older than retention window."""
    normalized_days = _normalize_retention_days(retention_days)
    normalized_version = _normalize_optional_version(diagnostics_version)
    now = now_utc.astimezone(timezone.utc) if now_utc is not None else datetime.now(timezone.utc)
    cutoff = now - timedelta(days=normalized_days)

    where_clause = IngestDiagnosticsRun.created_at < cutoff
    if normalized_version is not None:
        where_clause = where_clause & (IngestDiagnosticsRun.diagnostics_version == normalized_version)

    matched_rows = int(
        db.scalar(
            select(func.count())
            .select_from(IngestDiagnosticsRun)
            .where(where_clause)
        )
        or 0
    )
    deleted_rows = 0
    if not dry_run and matched_rows > 0:
        result = db.execute(delete(IngestDiagnosticsRun).where(where_clause))
        deleted_rows = int(result.rowcount or 0)

    return IngestDiagnosticsPurgeResult(
        retention_days=normalized_days,
        cutoff_utc=cutoff,
        diagnostics_version=normalized_version,
        dry_run=bool(dry_run),
        matched_rows=matched_rows,
        deleted_rows=deleted_rows,
    )


def merge_verification_status(*statuses: VerificationStatus) -> VerificationStatus:
    current = VerificationStatus.PASS
    for status in statuses:
        if _STATUS_ORDER[status] > _STATUS_ORDER[current]:
            current = status
    return current


def compute_drift_status(
    *,
    matches_in_window: int,
    matches_with_odds: int = 0,
    coverage_pct: float,
    previous_matches_with_odds: int,
    delta_pct: float,
    refresh_partial_ratio: float,
    refresh_failed_ratio: float,
    stale_scheduled_matches: int = 0,
    competition_payload_degraded: bool = False,
    mapping_coverage_low: bool = False,
    provider_rate_limited: bool = False,
    matches_present_but_no_odds: bool = False,
    market_unavailable_count: int = 0,
    bookmaker_empty_payload_count: int = 0,
    provider_request_failure_count: int = 0,
) -> tuple[VerificationStatus, list[str]]:
    status = VerificationStatus.PASS
    reasons: list[str] = []
    coverage_degraded = market_unavailable_count > 0 or bookmaker_empty_payload_count > 0
    external_or_mapping_degraded = (
        competition_payload_degraded
        or mapping_coverage_low
        or provider_rate_limited
        or coverage_degraded
        or provider_request_failure_count > 0
    )

    if matches_in_window == 0:
        status = merge_verification_status(status, VerificationStatus.WARN)
        reasons.append('no_matches_in_window')

    if competition_payload_degraded:
        status = merge_verification_status(status, VerificationStatus.WARN)
        reasons.append('competition_payload_degraded')
    if mapping_coverage_low:
        status = merge_verification_status(status, VerificationStatus.WARN)
        reasons.append('mapping_coverage_low')
    if provider_rate_limited:
        status = merge_verification_status(status, VerificationStatus.WARN)
        reasons.append('provider_rate_limited')
    if provider_request_failure_count > 0:
        status = merge_verification_status(status, VerificationStatus.WARN)
        reasons.append('provider_request_failures')
    if market_unavailable_count > 0:
        status = merge_verification_status(status, VerificationStatus.WARN)
        reasons.append('market_unavailable')
    if bookmaker_empty_payload_count > 0:
        status = merge_verification_status(status, VerificationStatus.WARN)
        reasons.append('bookmaker_empty_payload')

    if matches_in_window > 0 and (matches_present_but_no_odds or matches_with_odds == 0):
        reasons.append('matches_present_but_no_odds')
        status = merge_verification_status(
            status,
            VerificationStatus.WARN if external_or_mapping_degraded else VerificationStatus.FAIL,
        )
    elif matches_in_window > 0 and coverage_pct < _DRIFT_COVERAGE_FAIL_THRESHOLD:
        status = merge_verification_status(
            status,
            VerificationStatus.WARN if external_or_mapping_degraded else VerificationStatus.FAIL,
        )
        if not external_or_mapping_degraded:
            reasons.append('low_odds_coverage')
    elif matches_in_window > 0 and coverage_pct < _DRIFT_COVERAGE_WARN_THRESHOLD:
        status = merge_verification_status(status, VerificationStatus.WARN)
        if not external_or_mapping_degraded:
            reasons.append('weak_odds_coverage')

    if previous_matches_with_odds > 0 and delta_pct <= _DRIFT_DELTA_FAIL_THRESHOLD:
        status = merge_verification_status(
            status,
            VerificationStatus.WARN if external_or_mapping_degraded else VerificationStatus.FAIL,
        )
        if not external_or_mapping_degraded:
            reasons.append('matches_with_odds_drop_gt_40pct')
    elif previous_matches_with_odds > 0 and delta_pct <= _DRIFT_DELTA_WARN_THRESHOLD:
        status = merge_verification_status(status, VerificationStatus.WARN)
        if not external_or_mapping_degraded:
            reasons.append('matches_with_odds_drop_gt_20pct')

    if refresh_partial_ratio >= _DRIFT_PARTIAL_FAIL_THRESHOLD:
        status = merge_verification_status(
            status,
            VerificationStatus.WARN if external_or_mapping_degraded else VerificationStatus.FAIL,
        )
        reasons.append('refresh_partial_ratio_high')
    elif refresh_partial_ratio >= _DRIFT_PARTIAL_WARN_THRESHOLD:
        status = merge_verification_status(status, VerificationStatus.WARN)
        reasons.append('refresh_partial_ratio_warn')

    if refresh_failed_ratio >= _DRIFT_FAILED_FAIL_THRESHOLD:
        status = merge_verification_status(
            status,
            VerificationStatus.WARN if external_or_mapping_degraded else VerificationStatus.FAIL,
        )
        reasons.append('refresh_failed_ratio_high')

    if stale_scheduled_matches > 0:
        status = merge_verification_status(status, VerificationStatus.WARN)
        reasons.append('stale_scheduled_matches_present')

    return status, sorted(set(reasons))


def compute_ops_gate_status(
    *,
    pipeline_status: VerificationStatus,
    data_health_statuses: dict[str, VerificationStatus],
    drift_statuses: dict[str, VerificationStatus],
) -> tuple[VerificationStatus, list[str], list[str]]:
    status = VerificationStatus.PASS
    reasons: list[str] = []
    recommendations: list[str] = []

    if pipeline_status == VerificationStatus.FAIL:
        status = merge_verification_status(status, VerificationStatus.FAIL)
        reasons.append('pipeline_overall_fail')
    elif pipeline_status == VerificationStatus.WARN:
        status = merge_verification_status(status, VerificationStatus.WARN)
        reasons.append('pipeline_overall_warn')

    data_health_fail = sorted(
        code for code, item_status in data_health_statuses.items() if item_status == VerificationStatus.FAIL
    )
    data_health_warn = sorted(
        code for code, item_status in data_health_statuses.items() if item_status == VerificationStatus.WARN
    )
    blocking_data_health_fail = [code for code in data_health_fail if code not in _NON_BLOCKING_GATE_COMPETITIONS]
    non_blocking_data_health_fail = [code for code in data_health_fail if code in _NON_BLOCKING_GATE_COMPETITIONS]
    if blocking_data_health_fail:
        status = merge_verification_status(status, VerificationStatus.FAIL)
        reasons.append(f'data_health_fail::{";".join(blocking_data_health_fail)}')
    if non_blocking_data_health_fail:
        status = merge_verification_status(status, VerificationStatus.WARN)
        reasons.append(f'data_health_warn::{";".join(non_blocking_data_health_fail)}')
    if data_health_warn:
        status = merge_verification_status(status, VerificationStatus.WARN)
        reasons.append(f'data_health_warn::{";".join(data_health_warn)}')

    drift_fail = sorted(
        code for code, item_status in drift_statuses.items() if item_status == VerificationStatus.FAIL
    )
    drift_warn = sorted(
        code for code, item_status in drift_statuses.items() if item_status == VerificationStatus.WARN
    )
    blocking_drift_fail = [code for code in drift_fail if code not in _NON_BLOCKING_GATE_COMPETITIONS]
    non_blocking_drift_fail = [code for code in drift_fail if code in _NON_BLOCKING_GATE_COMPETITIONS]
    if blocking_drift_fail:
        status = merge_verification_status(status, VerificationStatus.FAIL)
        reasons.append(f'drift_fail::{";".join(blocking_drift_fail)}')
    if non_blocking_drift_fail:
        status = merge_verification_status(status, VerificationStatus.WARN)
        reasons.append(f'drift_warn::{";".join(non_blocking_drift_fail)}')
    if drift_warn:
        status = merge_verification_status(status, VerificationStatus.WARN)
        reasons.append(f'drift_warn::{";".join(drift_warn)}')

    if any(reason.startswith('pipeline_overall_') for reason in reasons):
        recommendations.append('Revisa `admin/pipeline-verification` para identificar la fase exacta degradada.')
    if data_health_fail or data_health_warn:
        recommendations.append(
            'Prioriza `admin/data-health` en competiciones con WARN/FAIL y relanza refresh/backfill donde falte cobertura.'
        )
    if drift_fail or drift_warn:
        recommendations.append(
            'Consulta `admin/drift-monitor` para caída de cobertura y ratio de refresh partial/failed antes de activar picks.'
        )

    return status, sorted(set(reasons)), recommendations


def safe_ratio(numerator: int, denominator: int) -> float:
    if denominator <= 0:
        return 0.0
    return max(0.0, min(1.0, float(numerator) / float(denominator)))


def freshness_score(
    value: datetime | None,
    *,
    now_utc: datetime,
    green_hours: int,
    amber_hours: int,
) -> float:
    if value is None:
        return 0.0
    age = now_utc - value
    if age <= timedelta(hours=max(1, green_hours)):
        return 1.0
    if age <= timedelta(hours=max(green_hours + 1, amber_hours)):
        return 0.5
    return 0.0


def map_ingest_diagnostics_run_summary(row: IngestDiagnosticsRun) -> IngestDiagnosticsRunSummary:
    competitions = row.competitions if isinstance(row.competitions, list) else []
    markets = row.markets if isinstance(row.markets, list) else []
    warnings = row.warnings if isinstance(row.warnings, list) else []
    return IngestDiagnosticsRunSummary(
        id=row.id,
        refreshed_at=row.refreshed_at,
        created_at=row.created_at,
        diagnostics_version=row.diagnostics_version,
        season=row.season,
        competitions=[str(item) for item in competitions],
        markets=[str(item) for item in markets],
        refresh_matches=bool(row.refresh_matches),
        refresh_odds=bool(row.refresh_odds),
        warnings_count=len(warnings),
        matches_upserted_total=max(0, int(row.matches_upserted_total)),
        odds_snapshots_inserted_total=max(0, int(row.odds_snapshots_inserted_total)),
        odds_discard_total=max(0, int(row.odds_discard_total)),
        odds_rate_limited_runs=max(0, int(row.odds_rate_limited_runs)),
    )


def list_ingest_diagnostics_runs(
    db: Session,
    *,
    limit: int,
    diagnostics_version: str | None,
) -> AdminIngestDiagnosticsRunsResponse:
    stmt = select(IngestDiagnosticsRun).order_by(IngestDiagnosticsRun.created_at.desc()).limit(limit)
    if diagnostics_version:
        stmt = stmt.where(IngestDiagnosticsRun.diagnostics_version == diagnostics_version.strip())
    rows = db.scalars(stmt).all()
    return AdminIngestDiagnosticsRunsResponse(items=[map_ingest_diagnostics_run_summary(row) for row in rows])


def get_ingest_diagnostics_run_detail(
    db: Session,
    *,
    run_id: int,
) -> AdminIngestDiagnosticsRunDetailResponse | None:
    row = db.get(IngestDiagnosticsRun, run_id)
    if row is None:
        return None

    return AdminIngestDiagnosticsRunDetailResponse(
        summary=map_ingest_diagnostics_run_summary(row),
        warnings=list(row.warnings) if isinstance(row.warnings, list) else [],
        diagnostics_summary=row.diagnostics_summary if isinstance(row.diagnostics_summary, dict) else {},
        diagnostics=row.diagnostics_payload if isinstance(row.diagnostics_payload, dict) else {},
    )


def _coerce_str_list(values: list[str] | Any) -> list[str]:
    if not isinstance(values, list):
        return []
    result: list[str] = []
    for item in values:
        if isinstance(item, str):
            clean = item.strip()
            if clean:
                result.append(clean)
    return result


def _coerce_int_dict(values: Mapping[str, Any] | Any) -> dict[str, int]:
    if not isinstance(values, Mapping):
        return {}
    result: dict[str, int] = {}
    for key, value in values.items():
        if not isinstance(key, str):
            continue
        try:
            number = int(value)
        except (TypeError, ValueError):
            number = 0
        result[key] = max(0, number)
    return result


def _coerce_nested_int_dict(values: Mapping[str, Any] | Any) -> dict[str, dict[str, int]]:
    if not isinstance(values, Mapping):
        return {}
    result: dict[str, dict[str, int]] = {}
    for source, source_values in values.items():
        if not isinstance(source, str):
            continue
        result[source] = _coerce_int_dict(source_values)
    return result


def _normalize_retention_days(value: int | Any) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        raise ValueError(f'Invalid retention_days: {value!r}') from None
    if parsed < 1:
        raise ValueError(f'retention_days must be >= 1, got {parsed}')
    return parsed


def _normalize_optional_version(value: str | None | Any) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError(f'Invalid diagnostics_version: {value!r}')
    clean = value.strip()
    return clean or None
