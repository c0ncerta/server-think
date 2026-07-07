"""Helpers for historical evaluation and reporting."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Mapping

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.models import EvaluationReport
from app.schemas import AdminEvaluationReportDetailResponse, AdminEvaluationReportsResponse, EvaluationReportSummary
from app.services.market_catalog_service import EXPERIMENTAL_MARKETS, PRODUCTION_MARKETS


@dataclass(slots=True)
class EvaluationPick:
    market: str
    structure_penalty: float
    structure_tier: str
    won: bool
    stake_units: float
    profit_units: float
    ev_blended: float
    composite_score: float
    goal_feature_quality: str = 'UNKNOWN'
    confidence_tier: str = 'LOW'
    model_prob: float | None = None
    blended_prob: float | None = None
    clv_proxy_pct: float | None = None


@dataclass(slots=True)
class EvaluationReportSnapshot:
    report_type: str
    generated_at: datetime
    window_from: datetime
    window_to: datetime
    entry_hours_before_kickoff: float
    competitions: list[str]
    matches_considered: int
    picks: int
    hit_rate: float
    roi_pct: float
    avg_clv_proxy_pct: float


@dataclass(slots=True)
class EvaluationReportsPurgeResult:
    retention_days: int
    cutoff_utc: datetime
    report_type: str | None
    dry_run: bool
    matched_rows: int
    deleted_rows: int


@dataclass(slots=True)
class SettlementDecision:
    won: bool | None
    settled: bool
    skip_reason: str | None = None


PRODUCTION_SETTLEMENT_MARKETS = {market.key for market in PRODUCTION_MARKETS}
EXPERIMENTAL_SETTLEMENT_MARKETS = {market.key for market in EXPERIMENTAL_MARKETS}
EXPERIMENTAL_SETTLEMENT_MARKET_DEFINITIONS = {market.key: market for market in EXPERIMENTAL_MARKETS}


def penalty_tier(
    value: float,
    *,
    low_max: float = 0.05,
    medium_max: float = 0.15,
) -> str:
    """Map structure penalty (0-1) to a compact tier with configurable cutoffs."""
    p = max(0.0, min(1.0, value))
    low_bound = min(1.0, max(0.0, float(low_max)))
    medium_bound = min(1.0, max(low_bound, float(medium_max)))
    if p <= 0.0:
        return 'NONE'
    if p <= low_bound:
        return 'LOW'
    if p <= medium_bound:
        return 'MEDIUM'
    return 'HIGH'


def settle_selection_decision(
    *,
    market_key: str,
    selection: str,
    line: float | None,
    home_goals: int | None,
    away_goals: int | None,
) -> SettlementDecision:
    """Settle a selection with explicit skip reason when settlement is not possible."""
    normalized_market_key = market_key.strip().upper() if isinstance(market_key, str) else ''
    normalized_selection = selection.strip().upper() if isinstance(selection, str) else ''

    if home_goals is None or away_goals is None:
        return SettlementDecision(won=None, settled=False, skip_reason='missing_final_score')

    if normalized_market_key in EXPERIMENTAL_SETTLEMENT_MARKETS:
        return SettlementDecision(
            won=None,
            settled=False,
            skip_reason='experimental_market_settlement_not_implemented',
        )

    if normalized_market_key.startswith('OU_'):
        threshold = line if line is not None else _line_from_market_key(normalized_market_key)
        if threshold is None:
            return SettlementDecision(won=None, settled=False, skip_reason='missing_or_invalid_ou_line')
        total = home_goals + away_goals
        if normalized_selection == 'OVER':
            return SettlementDecision(won=total > threshold, settled=True)
        if normalized_selection == 'UNDER':
            return SettlementDecision(won=total < threshold, settled=True)
        return SettlementDecision(won=None, settled=False, skip_reason='unsupported_ou_selection')

    if normalized_market_key == 'MATCH_RESULT':
        if normalized_selection not in {'HOME', 'DRAW', 'AWAY'}:
            return SettlementDecision(
                won=None,
                settled=False,
                skip_reason='unsupported_match_result_selection',
            )
        if home_goals > away_goals:
            return SettlementDecision(won=normalized_selection == 'HOME', settled=True)
        if home_goals == away_goals:
            return SettlementDecision(won=normalized_selection == 'DRAW', settled=True)
        return SettlementDecision(won=normalized_selection == 'AWAY', settled=True)

    if normalized_market_key == 'BTTS':
        both_score = home_goals > 0 and away_goals > 0
        if normalized_selection == 'YES':
            return SettlementDecision(won=both_score, settled=True)
        if normalized_selection == 'NO':
            return SettlementDecision(won=not both_score, settled=True)
        return SettlementDecision(won=None, settled=False, skip_reason='unsupported_btts_selection')

    if normalized_market_key == 'DOUBLE_CHANCE':
        if normalized_selection == 'HOME_DRAW':
            return SettlementDecision(won=home_goals >= away_goals, settled=True)
        if normalized_selection == 'DRAW_AWAY':
            return SettlementDecision(won=away_goals >= home_goals, settled=True)
        if normalized_selection == 'HOME_AWAY':
            return SettlementDecision(won=home_goals != away_goals, settled=True)
        return SettlementDecision(won=None, settled=False, skip_reason='unsupported_double_chance_selection')

    if normalized_market_key == 'WIN_TO_NIL':
        if normalized_selection == 'HOME':
            return SettlementDecision(won=home_goals > 0 and away_goals == 0, settled=True)
        if normalized_selection == 'AWAY':
            return SettlementDecision(won=away_goals > 0 and home_goals == 0, settled=True)
        return SettlementDecision(won=None, settled=False, skip_reason='unsupported_win_to_nil_selection')

    if normalized_market_key in PRODUCTION_SETTLEMENT_MARKETS:
        return SettlementDecision(
            won=None,
            settled=False,
            skip_reason='settlement_not_implemented_for_market',
        )
    return SettlementDecision(won=None, settled=False, skip_reason='unsupported_market_for_settlement')


def settle_selection(
    *,
    market_key: str,
    selection: str,
    line: float | None,
    home_goals: int | None,
    away_goals: int | None,
) -> bool | None:
    """Backward-compatible settlement helper returning only won/None."""
    decision = settle_selection_decision(
        market_key=market_key,
        selection=selection,
        line=line,
        home_goals=home_goals,
        away_goals=away_goals,
    )
    return decision.won


def run_experimental_settlement_dry_run(
    *,
    market_keys: list[str],
    home_goals: int | None,
    away_goals: int | None,
) -> dict[str, Any]:
    """Run synthetic settlement checks for experimental markets (no picks/stakes)."""
    normalized_keys = sorted(
        {
            market_key.strip().upper()
            for market_key in market_keys
            if isinstance(market_key, str) and market_key.strip()
        }
    )
    skip_reasons: dict[str, int] = {}
    candidates = 0
    settled = 0

    for market_key in normalized_keys:
        definition = EXPERIMENTAL_SETTLEMENT_MARKET_DEFINITIONS.get(market_key)
        if definition is not None:
            selection = 'OVER' if 'OVER' in definition.selections else (definition.selections[0] if definition.selections else '')
            line = definition.default_line
        else:
            selection = 'OVER'
            line = None

        decision = settle_selection_decision(
            market_key=market_key,
            selection=selection,
            line=line,
            home_goals=home_goals,
            away_goals=away_goals,
        )
        candidates += 1
        if decision.settled:
            settled += 1
        if decision.skip_reason:
            skip_reasons[decision.skip_reason] = skip_reasons.get(decision.skip_reason, 0) + 1

    return {
        'markets': normalized_keys,
        'candidates': candidates,
        'settled': settled,
        'skip_reasons': dict(sorted(skip_reasons.items())),
    }


def clv_proxy_pct(entry_odds: float | None, closing_odds: float | None) -> float | None:
    """Proxy CLV in percent: positive when entry price beats close."""
    if not entry_odds or not closing_odds or entry_odds <= 1 or closing_odds <= 1:
        return None
    return round(((entry_odds / closing_odds) - 1.0) * 100.0, 4)


def map_evaluation_report_summary(row: EvaluationReport) -> EvaluationReportSummary:
    competitions = row.competitions if isinstance(row.competitions, list) else []
    return EvaluationReportSummary(
        id=row.id,
        report_type=row.report_type,
        generated_at=row.generated_at,
        created_at=row.created_at,
        window_from=row.window_from,
        window_to=row.window_to,
        entry_hours_before_kickoff=row.entry_hours_before_kickoff,
        competitions=[str(item) for item in competitions],
        matches_considered=row.matches_considered,
        picks=row.picks,
        hit_rate=row.hit_rate,
        roi_pct=row.roi_pct,
        avg_clv_proxy_pct=row.avg_clv_proxy_pct,
    )


def extract_settlement_skip_reasons(report_payload: dict[str, object]) -> dict[str, int]:
    raw = report_payload.get('settlement_skip_reasons')
    if not isinstance(raw, dict):
        return {}

    parsed: dict[str, int] = {}
    for key, value in raw.items():
        if not isinstance(key, str) or not key.strip():
            continue
        try:
            count = int(value)
        except (TypeError, ValueError):
            continue
        if count < 0:
            continue
        parsed[key] = count
    return dict(sorted(parsed.items()))


def list_evaluation_report_summaries(
    db: Session,
    *,
    limit: int,
    report_type: str,
) -> AdminEvaluationReportsResponse:
    stmt = (
        select(EvaluationReport)
        .where(EvaluationReport.report_type == report_type)
        .order_by(EvaluationReport.created_at.desc())
        .limit(limit)
    )
    rows = db.scalars(stmt).all()
    return AdminEvaluationReportsResponse(items=[map_evaluation_report_summary(row) for row in rows])


def get_evaluation_report_detail(
    db: Session,
    *,
    report_id: int,
) -> AdminEvaluationReportDetailResponse | None:
    row = db.get(EvaluationReport, report_id)
    if row is None:
        return None

    report_payload = row.report_payload if isinstance(row.report_payload, dict) else {}
    return AdminEvaluationReportDetailResponse(
        summary=map_evaluation_report_summary(row),
        settlement_skip_reasons=extract_settlement_skip_reasons(report_payload),
        report=report_payload,
    )


def purge_evaluation_reports(
    db: Session,
    *,
    retention_days: int,
    report_type: str | None = None,
    dry_run: bool = False,
    now_utc: datetime | None = None,
) -> EvaluationReportsPurgeResult:
    """Delete historical evaluation reports older than the retention window."""
    normalized_days = _normalize_retention_days(retention_days)
    normalized_report_type = _normalize_optional_report_type(report_type)
    now = now_utc.astimezone(timezone.utc) if now_utc is not None else datetime.now(timezone.utc)
    cutoff = now - timedelta(days=normalized_days)

    where_clause = EvaluationReport.created_at < cutoff
    if normalized_report_type is not None:
        where_clause = where_clause & (EvaluationReport.report_type == normalized_report_type)

    matched_rows = int(
        db.scalar(
            select(func.count())
            .select_from(EvaluationReport)
            .where(where_clause)
        )
        or 0
    )
    deleted_rows = 0
    if not dry_run and matched_rows > 0:
        result = db.execute(delete(EvaluationReport).where(where_clause))
        deleted_rows = int(result.rowcount or 0)

    return EvaluationReportsPurgeResult(
        retention_days=normalized_days,
        cutoff_utc=cutoff,
        report_type=normalized_report_type,
        dry_run=bool(dry_run),
        matched_rows=matched_rows,
        deleted_rows=deleted_rows,
    )


def summarize_picks(picks: list[EvaluationPick]) -> dict[str, float | int]:
    """Compute aggregate evaluation metrics for a pick set."""
    total = len(picks)
    if total == 0:
        return {
            'picks': 0,
            'wins': 0,
            'hit_rate': 0.0,
            'total_stake_units': 0.0,
            'total_profit_units': 0.0,
            'roi_pct': 0.0,
            'avg_ev_blended': 0.0,
            'avg_structure_penalty': 0.0,
            'avg_composite_score': 0.0,
            'clv_samples': 0,
            'avg_clv_proxy_pct': 0.0,
        }

    wins = sum(1 for pick in picks if pick.won)
    total_stake = sum(pick.stake_units for pick in picks)
    total_profit = sum(pick.profit_units for pick in picks)
    hit_rate = wins / total
    roi = (total_profit / total_stake) if total_stake > 0 else 0.0

    avg_ev = sum(pick.ev_blended for pick in picks) / total
    avg_penalty = sum(pick.structure_penalty for pick in picks) / total
    avg_composite = sum(pick.composite_score for pick in picks) / total
    clv_values = [pick.clv_proxy_pct for pick in picks if pick.clv_proxy_pct is not None]
    clv_samples = len(clv_values)
    avg_clv = (sum(clv_values) / clv_samples) if clv_samples else 0.0

    return {
        'picks': total,
        'wins': wins,
        'hit_rate': round(hit_rate, 4),
        'total_stake_units': round(total_stake, 4),
        'total_profit_units': round(total_profit, 4),
        'roi_pct': round(roi * 100, 4),
        'avg_ev_blended': round(avg_ev, 4),
        'avg_structure_penalty': round(avg_penalty, 4),
        'avg_composite_score': round(avg_composite, 4),
        'clv_samples': clv_samples,
        'avg_clv_proxy_pct': round(avg_clv, 4),
    }


def summarize_grouped(
    picks: list[EvaluationPick],
    key_fn: Callable[[EvaluationPick], str],
) -> dict[str, dict[str, float | int]]:
    """Group picks by key and compute summarize_picks per group."""
    grouped: dict[str, list[EvaluationPick]] = {}
    for pick in picks:
        grouped.setdefault(key_fn(pick), []).append(pick)

    return {
        key: summarize_picks(items)
        for key, items in sorted(grouped.items(), key=lambda item: item[0])
    }


def summarize_calibration(
    picks: list[EvaluationPick],
    *,
    prob_attr: str = 'blended_prob',
    bins: int = 10,
) -> dict[str, Any]:
    """Compute calibration bins and errors for a probability attribute."""
    bucket_count = max(2, min(50, int(bins)))
    probs_and_outcomes: list[tuple[float, bool]] = []
    for pick in picks:
        prob = _coerce_probability(getattr(pick, prob_attr, None))
        if prob is None:
            continue
        probs_and_outcomes.append((prob, pick.won))

    totals = len(probs_and_outcomes)
    bucket_prob_sum = [0.0] * bucket_count
    bucket_win_sum = [0] * bucket_count
    bucket_items = [0] * bucket_count

    brier_sum = 0.0
    for prob, won in probs_and_outcomes:
        idx = min(bucket_count - 1, int(prob * bucket_count))
        bucket_prob_sum[idx] += prob
        bucket_win_sum[idx] += 1 if won else 0
        bucket_items[idx] += 1
        outcome = 1.0 if won else 0.0
        brier_sum += (prob - outcome) ** 2

    ece = 0.0
    max_abs_gap = 0.0
    by_bin: list[dict[str, Any]] = []

    for idx in range(bucket_count):
        range_from = idx / bucket_count
        range_to = (idx + 1) / bucket_count
        count = bucket_items[idx]

        avg_predicted_prob: float | None = None
        empirical_hit_rate: float | None = None
        abs_gap: float | None = None

        if count > 0:
            avg_predicted_prob = bucket_prob_sum[idx] / count
            empirical_hit_rate = bucket_win_sum[idx] / count
            raw_gap = abs(avg_predicted_prob - empirical_hit_rate)
            abs_gap = round(raw_gap, 4)
            ece += (count / totals) * raw_gap
            max_abs_gap = max(max_abs_gap, raw_gap)
            avg_predicted_prob = round(avg_predicted_prob, 4)
            empirical_hit_rate = round(empirical_hit_rate, 4)

        by_bin.append(
            {
                'bin_index': idx,
                'bin_label': f'{range_from:.2f}-{range_to:.2f}',
                'range_from': round(range_from, 4),
                'range_to': round(range_to, 4),
                'count': count,
                'avg_predicted_prob': avg_predicted_prob,
                'empirical_hit_rate': empirical_hit_rate,
                'abs_gap': abs_gap,
            }
        )

    brier_score = (brier_sum / totals) if totals > 0 else 0.0
    return {
        'probability_field': prob_attr,
        'bins': bucket_count,
        'samples': totals,
        'brier_score': round(brier_score, 4),
        'ece': round(ece, 4),
        'max_abs_gap': round(max_abs_gap, 4),
        'by_bin': by_bin,
    }


def summarize_grouped_calibration(
    picks: list[EvaluationPick],
    key_fn: Callable[[EvaluationPick], str],
    *,
    prob_attr: str = 'blended_prob',
    bins: int = 10,
) -> dict[str, dict[str, Any]]:
    """Group picks by key and compute summarize_calibration per group."""
    grouped: dict[str, list[EvaluationPick]] = {}
    for pick in picks:
        key = key_fn(pick)
        grouped.setdefault(key, []).append(pick)

    return {
        key: summarize_calibration(
            items,
            prob_attr=prob_attr,
            bins=bins,
        )
        for key, items in sorted(grouped.items(), key=lambda item: item[0])
    }


def compare_calibration_summaries(
    filtered: Mapping[str, Any] | None,
    all_selections: Mapping[str, Any] | None,
) -> dict[str, float | int]:
    """Compare filtered-picks calibration against all-settled-selections calibration."""
    filtered_row = filtered if isinstance(filtered, Mapping) else {}
    all_row = all_selections if isinstance(all_selections, Mapping) else {}

    filtered_samples = _coerce_int(filtered_row.get('samples'), default=0, minimum=0)
    all_samples = _coerce_int(all_row.get('samples'), default=0, minimum=0)

    filtered_brier = _coerce_float(filtered_row.get('brier_score'), default=0.0)
    all_brier = _coerce_float(all_row.get('brier_score'), default=0.0)
    filtered_ece = _coerce_float(filtered_row.get('ece'), default=0.0)
    all_ece = _coerce_float(all_row.get('ece'), default=0.0)
    filtered_max_gap = _coerce_float(filtered_row.get('max_abs_gap'), default=0.0)
    all_max_gap = _coerce_float(all_row.get('max_abs_gap'), default=0.0)

    sample_coverage_pct = (filtered_samples / all_samples * 100.0) if all_samples > 0 else 0.0

    return {
        'filtered_samples': filtered_samples,
        'all_samples': all_samples,
        'sample_coverage_pct': round(sample_coverage_pct, 2),
        'filtered_brier_score': round(filtered_brier, 4),
        'all_brier_score': round(all_brier, 4),
        'brier_score_gap': round(filtered_brier - all_brier, 4),
        'filtered_ece': round(filtered_ece, 4),
        'all_ece': round(all_ece, 4),
        'ece_gap': round(filtered_ece - all_ece, 4),
        'filtered_max_abs_gap': round(filtered_max_gap, 4),
        'all_max_abs_gap': round(all_max_gap, 4),
        'max_abs_gap_gap': round(filtered_max_gap - all_max_gap, 4),
    }


def compare_grouped_calibration_summaries(
    filtered_grouped: Mapping[str, Any] | None,
    all_grouped: Mapping[str, Any] | None,
) -> dict[str, dict[str, float | int]]:
    """Compare grouped calibration blocks (filtered vs all selections) per segment key."""
    filtered_map = filtered_grouped if isinstance(filtered_grouped, Mapping) else {}
    all_map = all_grouped if isinstance(all_grouped, Mapping) else {}

    keys = sorted(
        {
            key
            for key in list(filtered_map.keys()) + list(all_map.keys())
            if isinstance(key, str)
        }
    )

    result: dict[str, dict[str, float | int]] = {}
    for key in keys:
        filtered_row = filtered_map.get(key)
        all_row = all_map.get(key)
        result[key] = compare_calibration_summaries(
            filtered_row if isinstance(filtered_row, Mapping) else {},
            all_row if isinstance(all_row, Mapping) else {},
        )
    return result


def build_report_snapshot(
    report: Mapping[str, Any],
    *,
    report_type: str = 'structure_penalty_eval',
) -> EvaluationReportSnapshot:
    """Extract normalized metadata fields from a report payload."""
    now = datetime.now(timezone.utc)
    generated_at = _parse_datetime(report.get('generated_at'), default=now)

    window = report.get('window')
    if isinstance(window, Mapping):
        window_from = _parse_datetime(window.get('from'), default=generated_at)
        window_to = _parse_datetime(window.get('to'), default=generated_at)
    else:
        window_from = generated_at
        window_to = generated_at

    entry_hours = _coerce_float(report.get('entry_hours_before_kickoff'), default=6.0, minimum=0.0)
    competitions = _coerce_competitions(report.get('competitions'))
    matches_considered = _coerce_int(report.get('matches_considered'), default=0, minimum=0)

    overall = report.get('overall') if isinstance(report.get('overall'), Mapping) else {}
    picks = _coerce_int(overall.get('picks'), default=0, minimum=0)
    hit_rate = _coerce_float(overall.get('hit_rate'), default=0.0)
    roi_pct = _coerce_float(overall.get('roi_pct'), default=0.0)
    avg_clv_proxy_pct = _coerce_float(overall.get('avg_clv_proxy_pct'), default=0.0)

    return EvaluationReportSnapshot(
        report_type=report_type or 'structure_penalty_eval',
        generated_at=generated_at,
        window_from=window_from,
        window_to=window_to,
        entry_hours_before_kickoff=entry_hours,
        competitions=competitions,
        matches_considered=matches_considered,
        picks=picks,
        hit_rate=hit_rate,
        roi_pct=roi_pct,
        avg_clv_proxy_pct=avg_clv_proxy_pct,
    )


def save_report_snapshot(
    db: Session,
    report: Mapping[str, Any],
    *,
    report_type: str = 'structure_penalty_eval',
) -> EvaluationReport:
    """Persist a report payload and its summary metadata."""
    snapshot = build_report_snapshot(report, report_type=report_type)
    payload = dict(report)
    row = EvaluationReport(
        report_type=snapshot.report_type,
        generated_at=snapshot.generated_at,
        window_from=snapshot.window_from,
        window_to=snapshot.window_to,
        entry_hours_before_kickoff=snapshot.entry_hours_before_kickoff,
        competitions=snapshot.competitions,
        matches_considered=snapshot.matches_considered,
        picks=snapshot.picks,
        hit_rate=snapshot.hit_rate,
        roi_pct=snapshot.roi_pct,
        avg_clv_proxy_pct=snapshot.avg_clv_proxy_pct,
        report_payload=payload,
    )
    db.add(row)
    db.flush()
    return row


def find_report_snapshot_by_signature(
    db: Session,
    *,
    report_type: str,
    window_from: datetime,
    window_to: datetime,
    entry_hours_before_kickoff: float,
    competitions: list[str],
    calibration_bins: int | None = None,
) -> EvaluationReport | None:
    """Find the most recent persisted report with matching run signature."""
    normalized_competitions = sorted(
        {
            item.strip().upper()
            for item in competitions
            if isinstance(item, str) and item.strip()
        }
    )
    target_bins = None if calibration_bins is None else int(calibration_bins)

    candidates = list(
        db.scalars(
            select(EvaluationReport)
            .where(
                EvaluationReport.report_type == (report_type or 'structure_penalty_eval'),
                EvaluationReport.window_from == window_from,
                EvaluationReport.window_to == window_to,
                EvaluationReport.entry_hours_before_kickoff == float(entry_hours_before_kickoff),
            )
            .order_by(EvaluationReport.generated_at.desc())
            .limit(50)
        ).all()
    )
    for row in candidates:
        row_competitions = sorted(
            {
                str(item).strip().upper()
                for item in (row.competitions or [])
                if str(item).strip()
            }
        )
        if row_competitions != normalized_competitions:
            continue
        if target_bins is not None:
            payload = row.report_payload if isinstance(row.report_payload, dict) else {}
            row_bins_raw = payload.get('calibration_bins')
            try:
                row_bins = int(row_bins_raw)
            except (TypeError, ValueError):
                row_bins = None
            if row_bins != target_bins:
                continue
        return row
    return None


def _line_from_market_key(market_key: str) -> float | None:
    """Extract OU line from key shape like OU_2_5."""
    if not market_key.startswith('OU_'):
        return None
    suffix = market_key[3:]
    try:
        return float(suffix.replace('_', '.'))
    except ValueError:
        return None


def _parse_datetime(value: Any, *, default: datetime) -> datetime:
    if not isinstance(value, str):
        return default
    try:
        dt = datetime.fromisoformat(value.replace('Z', '+00:00'))
    except ValueError:
        return default
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _coerce_float(value: Any, *, default: float, minimum: float | None = None) -> float:
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        parsed = default
    if minimum is not None and parsed < minimum:
        return minimum
    return parsed


def _coerce_int(value: Any, *, default: int, minimum: int | None = None) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        parsed = default
    if minimum is not None and parsed < minimum:
        return minimum
    return parsed


def _coerce_competitions(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    result: list[str] = []
    for item in value:
        if isinstance(item, str) and item:
            result.append(item)
    return result


def _coerce_probability(value: Any) -> float | None:
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return None
    if parsed < 0:
        return 0.0
    if parsed > 1:
        return 1.0
    return parsed


def _normalize_retention_days(value: int) -> int:
    normalized = int(value)
    if normalized < 1:
        raise ValueError(f'retention_days must be >= 1, got {value}')
    return normalized


def _normalize_optional_report_type(value: str | None) -> str | None:
    if value is None:
        return None
    normalized = value.strip()
    return normalized or None
