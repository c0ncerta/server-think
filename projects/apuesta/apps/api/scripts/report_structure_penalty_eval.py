from __future__ import annotations

import argparse
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import select

from app.core.settings import get_settings
from app.database import SessionLocal
from app.models import Bankroll, Competition, Match, MatchStatus
from app.services.evaluation_service import (
    EvaluationPick,
    build_report_snapshot,
    clv_proxy_pct,
    compare_calibration_summaries,
    compare_grouped_calibration_summaries,
    find_report_snapshot_by_signature,
    penalty_tier,
    run_experimental_settlement_dry_run,
    save_report_snapshot,
    settle_selection_decision,
    summarize_calibration,
    summarize_grouped_calibration,
    summarize_grouped,
    summarize_picks,
)
from app.services.filter_service import evaluate_filter
from app.services.market_catalog_service import build_market_catalog
from app.services.modeling_service import compute_full_probabilities_enhanced_batch
from app.services.pricing_service import compute_all_pricing_for_match, get_all_bookmaker_odds_for_matches
from app.services.risk_service import compute_risk_adjusted_stake
from app.services.common import confidence_label


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description='Generate historical evaluation report segmented by market and structure-penalty tier.'
    )
    parser.add_argument(
        '--competition',
        action='append',
        choices=['PD', 'CL', 'EL'],
        help='Competition code. Can be repeated; default uses all supported competitions.',
    )
    parser.add_argument(
        '--days',
        type=int,
        default=180,
        help='Lookback window in days when --from/--to are not provided. Default: 180.',
    )
    parser.add_argument(
        '--entry-hours-before-kickoff',
        type=float,
        default=6.0,
        help='How many hours before kickoff to freeze entry odds. Default: 6.0.',
    )
    parser.add_argument(
        '--calibration-bins',
        type=int,
        default=10,
        help='Number of probability bins used for calibration summary. Default: 10.',
    )
    parser.add_argument(
        '--experimental-dry-run',
        action='store_true',
        help='Run synthetic settlement checks for enabled experimental markets (no picks/stakes).',
    )
    parser.add_argument('--from', dest='from_dt', type=str, default=None, help='ISO datetime start (UTC preferred).')
    parser.add_argument('--to', dest='to_dt', type=str, default=None, help='ISO datetime end (UTC preferred).')
    parser.add_argument(
        '--save-db',
        action='store_true',
        help='Persist report snapshot into DB table evaluation_reports.',
    )
    parser.add_argument(
        '--report-type',
        type=str,
        default='structure_penalty_eval',
        help='Report type tag used when --save-db is enabled. Default: structure_penalty_eval.',
    )
    parser.add_argument(
        '--reuse-existing-report',
        action='store_true',
        help='When --save-db is enabled, reuse an existing persisted report with the same signature.',
    )
    parser.add_argument('--output-json', type=str, default=None, help='Optional path to write JSON report.')
    parser.add_argument('--output-md', type=str, default=None, help='Optional path to write Markdown summary.')
    return parser.parse_args()


def _to_utc(value: str) -> datetime:
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _select_reference_odds(odds_infos: list[Any]) -> float | None:
    """Apply manual-priority rule used in pricing to pick a reference odd."""
    if not odds_infos:
        return None

    manual_infos = [info for info in odds_infos if getattr(info, 'source', 'api') == 'manual']
    if manual_infos:
        best_info = max(manual_infos, key=lambda x: x.captured_at)
        return float(best_info.odds)

    best_info = max(odds_infos, key=lambda x: x.odds)
    return float(best_info.odds)


def _render_markdown(report: dict[str, Any]) -> str:
    overall = report['overall']
    experimental_dry_run = (
        report.get('experimental_dry_run')
        if isinstance(report.get('experimental_dry_run'), dict)
        else {}
    )
    calibration = report.get('calibration') if isinstance(report.get('calibration'), dict) else {}
    blended_calibration = calibration.get('blended_prob') if isinstance(calibration, dict) else None
    model_calibration = calibration.get('model_prob') if isinstance(calibration, dict) else None
    all_calibration = (
        report.get('calibration_all_selections')
        if isinstance(report.get('calibration_all_selections'), dict)
        else {}
    )
    all_blended_calibration = (
        all_calibration.get('blended_prob')
        if isinstance(all_calibration.get('blended_prob'), dict)
        else None
    )
    all_model_calibration = (
        all_calibration.get('model_prob')
        if isinstance(all_calibration.get('model_prob'), dict)
        else None
    )
    selection_bias = report.get('selection_bias') if isinstance(report.get('selection_bias'), dict) else {}
    blended_bias = (
        selection_bias.get('blended_prob')
        if isinstance(selection_bias.get('blended_prob'), dict)
        else None
    )
    model_bias = (
        selection_bias.get('model_prob')
        if isinstance(selection_bias.get('model_prob'), dict)
        else None
    )
    lines = [
        '# Structure Penalty Evaluation',
        '',
        f"- Generated: `{report['generated_at']}`",
        f"- Window: `{report['window']['from']}` → `{report['window']['to']}`",
        f"- Competitions: `{', '.join(report['competitions'])}`",
        '',
        '## Overall',
        '',
        '| Picks | Hit rate | ROI | Profit (u) | Avg EV | Avg CLV | CLV samples |',
        '|---:|---:|---:|---:|---:|---:|---:|',
        (
            f"| {overall['picks']} | {float(overall['hit_rate']) * 100:.2f}% | {overall['roi_pct']:.2f}% | "
            f"{overall['total_profit_units']:.2f} | {float(overall['avg_ev_blended']) * 100:.2f}% | "
            f"{overall['avg_clv_proxy_pct']:.2f}% | {overall['clv_samples']} |"
        ),
    ]

    if isinstance(experimental_dry_run, dict):
        dry_run_enabled = bool(experimental_dry_run.get('enabled'))
        dry_run_candidates = int(experimental_dry_run.get('candidates', 0) or 0)
        dry_run_matches = int(experimental_dry_run.get('matches_with_candidates', 0) or 0)
        dry_run_skip = (
            experimental_dry_run.get('skip_reasons')
            if isinstance(experimental_dry_run.get('skip_reasons'), dict)
            else {}
        )
        if dry_run_enabled or dry_run_candidates > 0:
            lines += [
                '',
                '## Experimental Dry Run',
                '',
                f"- Enabled: `{str(dry_run_enabled).lower()}`",
                f"- Candidates: `{dry_run_candidates}`",
                f"- Matches with candidates: `{dry_run_matches}`",
                '',
                '| Skip reason | Count |',
                '|---|---:|',
            ]
            if dry_run_skip:
                for reason in sorted(dry_run_skip.keys()):
                    lines.append(f"| {reason} | {int(dry_run_skip.get(reason) or 0)} |")
            else:
                lines.append('| n/a | 0 |')

    if isinstance(blended_calibration, dict) or isinstance(model_calibration, dict):
        lines += [
            '',
            '## Calibration',
            '',
            '| Signal | Samples | Brier | ECE | Max gap |',
            '|---|---:|---:|---:|---:|',
        ]
        if isinstance(blended_calibration, dict):
            lines.append(
                f"| blended_prob | {blended_calibration.get('samples', 0)} | "
                f"{float(blended_calibration.get('brier_score', 0.0)):.4f} | "
                f"{float(blended_calibration.get('ece', 0.0)):.4f} | "
                f"{float(blended_calibration.get('max_abs_gap', 0.0)):.4f} |"
            )
        if isinstance(model_calibration, dict):
            lines.append(
                f"| model_prob | {model_calibration.get('samples', 0)} | "
                f"{float(model_calibration.get('brier_score', 0.0)):.4f} | "
                f"{float(model_calibration.get('ece', 0.0)):.4f} | "
                f"{float(model_calibration.get('max_abs_gap', 0.0)):.4f} |"
            )

    if isinstance(all_blended_calibration, dict) or isinstance(all_model_calibration, dict):
        lines += [
            '',
            '## Calibration (All Settled Selections)',
            '',
            '| Signal | Samples | Brier | ECE | Max gap |',
            '|---|---:|---:|---:|---:|',
        ]
        if isinstance(all_blended_calibration, dict):
            lines.append(
                f"| blended_prob | {all_blended_calibration.get('samples', 0)} | "
                f"{float(all_blended_calibration.get('brier_score', 0.0)):.4f} | "
                f"{float(all_blended_calibration.get('ece', 0.0)):.4f} | "
                f"{float(all_blended_calibration.get('max_abs_gap', 0.0)):.4f} |"
            )
        if isinstance(all_model_calibration, dict):
            lines.append(
                f"| model_prob | {all_model_calibration.get('samples', 0)} | "
                f"{float(all_model_calibration.get('brier_score', 0.0)):.4f} | "
                f"{float(all_model_calibration.get('ece', 0.0)):.4f} | "
                f"{float(all_model_calibration.get('max_abs_gap', 0.0)):.4f} |"
            )

    if isinstance(blended_bias, dict) or isinstance(model_bias, dict):
        lines += [
            '',
            '## Selection Bias (Filtered vs All)',
            '',
            '| Signal | Filtered samples | All samples | Coverage | ΔBrier | ΔECE | ΔMax gap |',
            '|---|---:|---:|---:|---:|---:|---:|',
        ]
        if isinstance(blended_bias, dict):
            lines.append(
                f"| blended_prob | {int(blended_bias.get('filtered_samples', 0) or 0)} | "
                f"{int(blended_bias.get('all_samples', 0) or 0)} | "
                f"{float(blended_bias.get('sample_coverage_pct', 0.0)):.2f}% | "
                f"{float(blended_bias.get('brier_score_gap', 0.0)):.4f} | "
                f"{float(blended_bias.get('ece_gap', 0.0)):.4f} | "
                f"{float(blended_bias.get('max_abs_gap_gap', 0.0)):.4f} |"
            )
        if isinstance(model_bias, dict):
            lines.append(
                f"| model_prob | {int(model_bias.get('filtered_samples', 0) or 0)} | "
                f"{int(model_bias.get('all_samples', 0) or 0)} | "
                f"{float(model_bias.get('sample_coverage_pct', 0.0)):.2f}% | "
                f"{float(model_bias.get('brier_score_gap', 0.0)):.4f} | "
                f"{float(model_bias.get('ece_gap', 0.0)):.4f} | "
                f"{float(model_bias.get('max_abs_gap_gap', 0.0)):.4f} |"
            )

    if isinstance(blended_calibration, dict):
        bins = blended_calibration.get('by_bin')
        lines += [
            '',
            '### Calibration Bins (blended_prob)',
            '',
            '| Bin | Picks | Avg p | Hit rate | Abs gap |',
            '|---|---:|---:|---:|---:|',
        ]
        populated_bins: list[dict[str, Any]] = []
        if isinstance(bins, list):
            for row in bins:
                if isinstance(row, dict) and int(row.get('count', 0) or 0) > 0:
                    populated_bins.append(row)

        if not populated_bins:
            lines.append('| n/a | 0 | - | - | - |')
        else:
            for row in populated_bins:
                lines.append(
                    f"| {row.get('bin_label', 'n/a')} | {int(row.get('count', 0) or 0)} | "
                    f"{float(row.get('avg_predicted_prob', 0.0)):.4f} | "
                    f"{float(row.get('empirical_hit_rate', 0.0)):.4f} | "
                    f"{float(row.get('abs_gap', 0.0)):.4f} |"
                )

    lines += [
        '',
        '## By Penalty Tier',
        '',
        '| Tier | Picks | Hit rate | ROI | Avg CLV |',
        '|---|---:|---:|---:|---:|',
    ]

    for tier, stats in report['by_penalty_tier'].items():
        lines.append(
            f"| {tier} | {stats['picks']} | {float(stats['hit_rate']) * 100:.2f}% | "
            f"{stats['roi_pct']:.2f}% | {stats['avg_clv_proxy_pct']:.2f}% |"
        )

    lines += [
        '',
        '## By Market',
        '',
        '| Market | Picks | Hit rate | ROI | Avg CLV | Avg Penalty |',
        '|---|---:|---:|---:|---:|---:|',
    ]
    for market, stats in report['by_market'].items():
        lines.append(
            f"| {market} | {stats['picks']} | {float(stats['hit_rate']) * 100:.2f}% | "
            f"{stats['roi_pct']:.2f}% | {stats['avg_clv_proxy_pct']:.2f}% | "
            f"{float(stats['avg_structure_penalty']) * 100:.1f}% |"
        )

    by_confidence = report.get('by_confidence_tier')
    if isinstance(by_confidence, dict) and by_confidence:
        lines += [
            '',
            '## By Confidence Tier',
            '',
            '| Confidence | Picks | Hit rate | ROI | Avg CLV |',
            '|---|---:|---:|---:|---:|',
        ]
        for tier, stats in by_confidence.items():
            lines.append(
                f"| {tier} | {stats['picks']} | {float(stats['hit_rate']) * 100:.2f}% | "
                f"{stats['roi_pct']:.2f}% | {stats['avg_clv_proxy_pct']:.2f}% |"
            )

    by_feature_quality = report.get('by_goal_feature_quality')
    if isinstance(by_feature_quality, dict) and by_feature_quality:
        lines += [
            '',
            '## By Goal Feature Quality',
            '',
            '| Feature quality | Picks | Hit rate | ROI | Avg CLV |',
            '|---|---:|---:|---:|---:|',
        ]
        for quality, stats in by_feature_quality.items():
            lines.append(
                f"| {quality} | {stats['picks']} | {float(stats['hit_rate']) * 100:.2f}% | "
                f"{stats['roi_pct']:.2f}% | {stats['avg_clv_proxy_pct']:.2f}% |"
            )

    return '\n'.join(lines) + '\n'


def _build_report(args: argparse.Namespace) -> dict[str, Any]:
    settings = get_settings()
    now_utc = datetime.now(timezone.utc)
    market_catalog = build_market_catalog(settings=settings, include_experimental=True)
    catalog_items = market_catalog.get('items') if isinstance(market_catalog, dict) else []
    enabled_experimental_markets = sorted(
        {
            str(item.get('key', '')).strip().upper()
            for item in catalog_items
            if (
                isinstance(item, dict)
                and str(item.get('support_level', '')).strip().lower() == 'experimental'
                and bool(item.get('enabled'))
                and str(item.get('key', '')).strip()
            )
        }
    )
    thresholds = {
        'confidence': {
            'high_edge': settings.CONFIDENCE_HIGH_EDGE,
            'high_prob': settings.CONFIDENCE_HIGH_PROB,
            'medium_edge': settings.CONFIDENCE_MEDIUM_EDGE,
            'medium_prob': settings.CONFIDENCE_MEDIUM_PROB,
        },
        'penalty_tier': {
            'low_max': settings.EVAL_PENALTY_TIER_LOW_MAX,
            'medium_max': settings.EVAL_PENALTY_TIER_MEDIUM_MAX,
        },
    }

    to_dt = _to_utc(args.to_dt) if args.to_dt else now_utc
    from_dt = _to_utc(args.from_dt) if args.from_dt else (to_dt - timedelta(days=max(1, args.days)))
    if from_dt >= to_dt:
        raise ValueError('--from must be earlier than --to')

    picks: list[EvaluationPick] = []
    all_selections: list[EvaluationPick] = []
    skipped_insufficient_data = 0
    skipped_missing_odds = 0
    skipped_unsettled = 0
    settlement_skip_reasons: dict[str, int] = {}
    experimental_dry_run_candidates = 0
    experimental_dry_run_settled = 0
    experimental_dry_run_matches = 0
    experimental_dry_run_skip_reasons: dict[str, int] = {}

    with SessionLocal() as db:
        stmt = (
            select(Match, Competition.code.label('competition_code'))
            .join(Competition, Competition.id == Match.competition_id)
            .where(
                Match.status == MatchStatus.FINISHED,
                Match.kickoff_utc >= from_dt,
                Match.kickoff_utc <= to_dt,
                Match.home_goals.is_not(None),
                Match.away_goals.is_not(None),
            )
            .order_by(Match.kickoff_utc.asc())
        )
        if args.competition:
            stmt = stmt.where(Competition.code.in_(args.competition))

        rows = db.execute(stmt).all()
        if not rows:
            calibration_blended = summarize_calibration(
                [],
                prob_attr='blended_prob',
                bins=args.calibration_bins,
            )
            calibration_model = summarize_calibration(
                [],
                prob_attr='model_prob',
                bins=args.calibration_bins,
            )
            return {
                'generated_at': now_utc.isoformat(),
                'window': {'from': from_dt.isoformat(), 'to': to_dt.isoformat()},
                'entry_hours_before_kickoff': args.entry_hours_before_kickoff,
                'competitions': sorted(args.competition) if args.competition else ['ALL'],
                'matches_considered': 0,
                'skipped_insufficient_data': 0,
                'skipped_missing_odds': 0,
                'skipped_unsettled': 0,
                'settlement_skip_reasons': {},
                'experimental_dry_run': {
                    'enabled': bool(args.experimental_dry_run),
                    'configured_markets': enabled_experimental_markets,
                    'matches_with_candidates': 0,
                    'candidates': 0,
                    'settled': 0,
                    'skip_reasons': {},
                },
                'overall': summarize_picks([]),
                'by_market': {},
                'by_penalty_tier': {},
                'by_market_penalty_tier': {},
                'by_confidence_tier': {},
                'by_goal_feature_quality': {},
                'by_goal_feature_quality_confidence': {},
                'thresholds': thresholds,
                'calibration_bins': max(2, min(50, int(args.calibration_bins))),
                'calibration': {
                    'blended_prob': calibration_blended,
                    'model_prob': calibration_model,
                },
                'calibration_by_confidence': {
                    'blended_prob': {},
                    'model_prob': {},
                },
                'calibration_by_goal_feature_quality': {
                    'blended_prob': {},
                    'model_prob': {},
                },
                'calibration_all_selections': {
                    'blended_prob': calibration_blended,
                    'model_prob': calibration_model,
                },
                'calibration_by_confidence_all_selections': {
                    'blended_prob': {},
                    'model_prob': {},
                },
                'calibration_by_goal_feature_quality_all_selections': {
                    'blended_prob': {},
                    'model_prob': {},
                },
                'selection_bias': {
                    'blended_prob': compare_calibration_summaries(calibration_blended, calibration_blended),
                    'model_prob': compare_calibration_summaries(calibration_model, calibration_model),
                },
                'selection_bias_by_confidence': {
                    'blended_prob': {},
                    'model_prob': {},
                },
                'selection_bias_by_goal_feature_quality': {
                    'blended_prob': {},
                    'model_prob': {},
                },
            }

        matches = [row.Match for row in rows]
        match_ids = [m.id for m in matches]
        close_cutoff_by_match = {m.id: m.kickoff_utc for m in matches}
        entry_cutoff_by_match = {
            m.id: (m.kickoff_utc - timedelta(hours=max(0.0, args.entry_hours_before_kickoff)))
            for m in matches
        }

        probs_map = compute_full_probabilities_enhanced_batch(db, matches, settings)
        entry_book_odds = get_all_bookmaker_odds_for_matches(
            db,
            match_ids=match_ids,
            cutoff_by_match=entry_cutoff_by_match,
        )
        close_book_odds = get_all_bookmaker_odds_for_matches(
            db,
            match_ids=match_ids,
            cutoff_by_match=close_cutoff_by_match,
        )

        bankroll_units = float(db.scalar(select(Bankroll.units).limit(1)) or 1000.0)

        for row in rows:
            match = row.Match
            enhanced = probs_map.get(match.id)
            if enhanced is None:
                skipped_insufficient_data += 1
                continue

            if args.experimental_dry_run and enabled_experimental_markets:
                dry_run_result = run_experimental_settlement_dry_run(
                    market_keys=enabled_experimental_markets,
                    home_goals=match.home_goals,
                    away_goals=match.away_goals,
                )
                dry_run_candidates = int(dry_run_result.get('candidates', 0) or 0)
                dry_run_settled = int(dry_run_result.get('settled', 0) or 0)
                dry_run_skips = (
                    dry_run_result.get('skip_reasons')
                    if isinstance(dry_run_result.get('skip_reasons'), dict)
                    else {}
                )
                if dry_run_candidates > 0:
                    experimental_dry_run_matches += 1
                experimental_dry_run_candidates += dry_run_candidates
                experimental_dry_run_settled += dry_run_settled
                for reason, count in dry_run_skips.items():
                    if not isinstance(reason, str) or not reason.strip():
                        continue
                    try:
                        parsed_count = int(count)
                    except (TypeError, ValueError):
                        continue
                    if parsed_count <= 0:
                        continue
                    experimental_dry_run_skip_reasons[reason] = (
                        experimental_dry_run_skip_reasons.get(reason, 0) + parsed_count
                    )

            probs, data_quality = enhanced
            match_entry_odds = entry_book_odds.get(match.id, {})
            if not match_entry_odds:
                skipped_missing_odds += 1
                continue
            match_close_odds = close_book_odds.get(match.id, {})

            pricing_results = compute_all_pricing_for_match(
                probs=probs,
                data_quality=data_quality,
                all_bookmaker_odds=match_entry_odds,
                stale_hours=settings.FILTER_STALE_HOURS,
            )

            items_with_filter = []
            pass_count = 0
            for pricing in pricing_results:
                filter_result = evaluate_filter(
                    pricing,
                    min_blended_edge=settings.FILTER_MIN_BLENDED_EDGE,
                    min_data_quality=settings.FILTER_MIN_DATA_QUALITY,
                    stale_hours=settings.FILTER_STALE_HOURS,
                    max_model_market_divergence=settings.FILTER_MAX_MODEL_MARKET_DIVERGENCE,
                )
                settlement = settle_selection_decision(
                    market_key=pricing.market_key,
                    selection=pricing.selection,
                    line=pricing.line,
                    home_goals=match.home_goals,
                    away_goals=match.away_goals,
                )
                won = settlement.won
                if settlement.skip_reason:
                    settlement_skip_reasons[settlement.skip_reason] = (
                        settlement_skip_reasons.get(settlement.skip_reason, 0) + 1
                    )
                items_with_filter.append((pricing, filter_result, won))
                if filter_result.passes:
                    pass_count += 1

                if won is None or not pricing.best_available_odds or pricing.best_available_odds <= 1:
                    continue

                confidence_tier = confidence_label(
                    pricing.blended_edge,
                    pricing.blended_prob,
                    high_edge=settings.CONFIDENCE_HIGH_EDGE,
                    high_prob=settings.CONFIDENCE_HIGH_PROB,
                    medium_edge=settings.CONFIDENCE_MEDIUM_EDGE,
                    medium_prob=settings.CONFIDENCE_MEDIUM_PROB,
                )
                close_odds_infos = match_close_odds.get((pricing.market_key, pricing.selection), [])
                close_odds = _select_reference_odds(close_odds_infos)
                clv_pct = clv_proxy_pct(pricing.best_available_odds, close_odds)
                penalty = filter_result.structure_penalty
                all_selections.append(
                    EvaluationPick(
                        market=pricing.market_key,
                        structure_penalty=penalty,
                        structure_tier=penalty_tier(
                            penalty,
                            low_max=settings.EVAL_PENALTY_TIER_LOW_MAX,
                            medium_max=settings.EVAL_PENALTY_TIER_MEDIUM_MAX,
                        ),
                        won=won,
                        stake_units=0.0,
                        profit_units=0.0,
                        ev_blended=pricing.ev_blended,
                        composite_score=filter_result.composite_score,
                        goal_feature_quality=pricing.goal_feature_quality or 'UNKNOWN',
                        confidence_tier=confidence_tier,
                        model_prob=pricing.model_prob,
                        blended_prob=pricing.blended_prob,
                        clv_proxy_pct=clv_pct,
                    )
                )

            match_exposure = 0.0
            for pricing, filter_result, won in items_with_filter:
                if not filter_result.passes:
                    continue

                risk = compute_risk_adjusted_stake(
                    p=pricing.blended_prob,
                    odds=pricing.best_available_odds or 1.0,
                    bankroll_units=bankroll_units,
                    uncertainty_score=pricing.uncertainty_score,
                    market_structure_penalty=filter_result.structure_penalty,
                    kelly_frac=settings.KELLY_FRACTION,
                    kelly_cap=settings.KELLY_CAP,
                    cap_per_match=settings.RISK_CAP_PER_MATCH,
                    cap_per_market=settings.RISK_CAP_PER_MARKET,
                    cap_per_competition=settings.RISK_CAP_PER_COMPETITION,
                    max_total_exposure=settings.RISK_MAX_TOTAL_EXPOSURE,
                    current_match_exposure=match_exposure,
                    same_match_pick_count=max(1, pass_count),
                )
                match_exposure += risk.kelly_capped

                if won is None:
                    skipped_unsettled += 1
                    continue

                if risk.stake_units <= 0 or not pricing.best_available_odds or pricing.best_available_odds <= 1:
                    continue

                close_odds_infos = match_close_odds.get((pricing.market_key, pricing.selection), [])
                close_odds = _select_reference_odds(close_odds_infos)
                clv_pct = clv_proxy_pct(pricing.best_available_odds, close_odds)

                profit = (
                    risk.stake_units * (pricing.best_available_odds - 1.0)
                    if won
                    else -risk.stake_units
                )
                penalty = risk.market_structure_penalty
                confidence_tier = confidence_label(
                    pricing.blended_edge,
                    pricing.blended_prob,
                    high_edge=settings.CONFIDENCE_HIGH_EDGE,
                    high_prob=settings.CONFIDENCE_HIGH_PROB,
                    medium_edge=settings.CONFIDENCE_MEDIUM_EDGE,
                    medium_prob=settings.CONFIDENCE_MEDIUM_PROB,
                )
                picks.append(
                    EvaluationPick(
                        market=pricing.market_key,
                        structure_penalty=penalty,
                        structure_tier=penalty_tier(
                            penalty,
                            low_max=settings.EVAL_PENALTY_TIER_LOW_MAX,
                            medium_max=settings.EVAL_PENALTY_TIER_MEDIUM_MAX,
                        ),
                        won=won,
                        stake_units=risk.stake_units,
                        profit_units=round(profit, 4),
                        ev_blended=pricing.ev_blended,
                        composite_score=filter_result.composite_score,
                        goal_feature_quality=pricing.goal_feature_quality or 'UNKNOWN',
                        confidence_tier=confidence_tier,
                        model_prob=pricing.model_prob,
                        blended_prob=pricing.blended_prob,
                        clv_proxy_pct=clv_pct,
                    )
                )

    calibration = {
        'blended_prob': summarize_calibration(
            picks,
            prob_attr='blended_prob',
            bins=args.calibration_bins,
        ),
        'model_prob': summarize_calibration(
            picks,
            prob_attr='model_prob',
            bins=args.calibration_bins,
        ),
    }
    calibration_all_selections = {
        'blended_prob': summarize_calibration(
            all_selections,
            prob_attr='blended_prob',
            bins=args.calibration_bins,
        ),
        'model_prob': summarize_calibration(
            all_selections,
            prob_attr='model_prob',
            bins=args.calibration_bins,
        ),
    }
    calibration_by_confidence = {
        'blended_prob': summarize_grouped_calibration(
            picks,
            lambda p: p.confidence_tier,
            prob_attr='blended_prob',
            bins=args.calibration_bins,
        ),
        'model_prob': summarize_grouped_calibration(
            picks,
            lambda p: p.confidence_tier,
            prob_attr='model_prob',
            bins=args.calibration_bins,
        ),
    }
    calibration_by_goal_feature_quality = {
        'blended_prob': summarize_grouped_calibration(
            picks,
            lambda p: p.goal_feature_quality,
            prob_attr='blended_prob',
            bins=args.calibration_bins,
        ),
        'model_prob': summarize_grouped_calibration(
            picks,
            lambda p: p.goal_feature_quality,
            prob_attr='model_prob',
            bins=args.calibration_bins,
        ),
    }
    calibration_by_confidence_all_selections = {
        'blended_prob': summarize_grouped_calibration(
            all_selections,
            lambda p: p.confidence_tier,
            prob_attr='blended_prob',
            bins=args.calibration_bins,
        ),
        'model_prob': summarize_grouped_calibration(
            all_selections,
            lambda p: p.confidence_tier,
            prob_attr='model_prob',
            bins=args.calibration_bins,
        ),
    }
    calibration_by_goal_feature_quality_all_selections = {
        'blended_prob': summarize_grouped_calibration(
            all_selections,
            lambda p: p.goal_feature_quality,
            prob_attr='blended_prob',
            bins=args.calibration_bins,
        ),
        'model_prob': summarize_grouped_calibration(
            all_selections,
            lambda p: p.goal_feature_quality,
            prob_attr='model_prob',
            bins=args.calibration_bins,
        ),
    }
    selection_bias = {
        'blended_prob': compare_calibration_summaries(
            calibration['blended_prob'],
            calibration_all_selections['blended_prob'],
        ),
        'model_prob': compare_calibration_summaries(
            calibration['model_prob'],
            calibration_all_selections['model_prob'],
        ),
    }
    selection_bias_by_confidence = {
        'blended_prob': compare_grouped_calibration_summaries(
            calibration_by_confidence['blended_prob'],
            calibration_by_confidence_all_selections['blended_prob'],
        ),
        'model_prob': compare_grouped_calibration_summaries(
            calibration_by_confidence['model_prob'],
            calibration_by_confidence_all_selections['model_prob'],
        ),
    }
    selection_bias_by_goal_feature_quality = {
        'blended_prob': compare_grouped_calibration_summaries(
            calibration_by_goal_feature_quality['blended_prob'],
            calibration_by_goal_feature_quality_all_selections['blended_prob'],
        ),
        'model_prob': compare_grouped_calibration_summaries(
            calibration_by_goal_feature_quality['model_prob'],
            calibration_by_goal_feature_quality_all_selections['model_prob'],
        ),
    }

    return {
        'generated_at': now_utc.isoformat(),
        'window': {'from': from_dt.isoformat(), 'to': to_dt.isoformat()},
        'entry_hours_before_kickoff': args.entry_hours_before_kickoff,
        'competitions': sorted(args.competition) if args.competition else ['ALL'],
        'matches_considered': len(rows),
        'skipped_insufficient_data': skipped_insufficient_data,
        'skipped_missing_odds': skipped_missing_odds,
        'skipped_unsettled': skipped_unsettled,
        'settlement_skip_reasons': dict(sorted(settlement_skip_reasons.items())),
        'experimental_dry_run': {
            'enabled': bool(args.experimental_dry_run),
            'configured_markets': enabled_experimental_markets,
            'matches_with_candidates': experimental_dry_run_matches,
            'candidates': experimental_dry_run_candidates,
            'settled': experimental_dry_run_settled,
            'skip_reasons': dict(sorted(experimental_dry_run_skip_reasons.items())),
        },
        'overall': summarize_picks(picks),
        'by_market': summarize_grouped(picks, lambda p: p.market),
        'by_penalty_tier': summarize_grouped(picks, lambda p: p.structure_tier),
        'by_market_penalty_tier': summarize_grouped(
            picks,
            lambda p: f'{p.market}::{p.structure_tier}',
        ),
        'by_confidence_tier': summarize_grouped(
            picks,
            lambda p: p.confidence_tier,
        ),
        'by_goal_feature_quality': summarize_grouped(
            picks,
            lambda p: p.goal_feature_quality,
        ),
        'by_goal_feature_quality_confidence': summarize_grouped(
            picks,
            lambda p: f'{p.goal_feature_quality}::{p.confidence_tier}',
        ),
        'thresholds': thresholds,
        'calibration_bins': max(2, min(50, int(args.calibration_bins))),
        'calibration': calibration,
        'calibration_by_confidence': calibration_by_confidence,
        'calibration_by_goal_feature_quality': calibration_by_goal_feature_quality,
        'calibration_all_selections': calibration_all_selections,
        'calibration_by_confidence_all_selections': calibration_by_confidence_all_selections,
        'calibration_by_goal_feature_quality_all_selections': calibration_by_goal_feature_quality_all_selections,
        'selection_bias': selection_bias,
        'selection_bias_by_confidence': selection_bias_by_confidence,
        'selection_bias_by_goal_feature_quality': selection_bias_by_goal_feature_quality,
    }


def main() -> int:
    args = _parse_args()
    if args.reuse_existing_report and not args.save_db:
        raise SystemExit('--reuse-existing-report requires --save-db.')

    report: dict[str, Any] | None = None
    saved_report_id: int | None = None
    reused_report = False

    if args.save_db and args.reuse_existing_report:
        if not args.from_dt or not args.to_dt:
            raise SystemExit('--reuse-existing-report requires both --from and --to for deterministic matching.')
        window_from = _to_utc(args.from_dt)
        window_to = _to_utc(args.to_dt)
        competitions_signature = sorted(args.competition) if args.competition else ['ALL']
        calibration_bins = max(2, min(50, int(args.calibration_bins)))
        with SessionLocal() as db:
            existing = find_report_snapshot_by_signature(
                db,
                report_type=args.report_type,
                window_from=window_from,
                window_to=window_to,
                entry_hours_before_kickoff=args.entry_hours_before_kickoff,
                competitions=competitions_signature,
                calibration_bins=calibration_bins,
            )
            if existing is not None and isinstance(existing.report_payload, dict):
                report = dict(existing.report_payload)
                saved_report_id = existing.id
                reused_report = True

    if report is None:
        report = _build_report(args)

    if args.save_db and not reused_report:
        with SessionLocal() as db:
            saved = save_report_snapshot(
                db,
                report,
                report_type=args.report_type,
            )
            db.commit()
            saved_report_id = saved.id

    overall = report['overall']
    snapshot = build_report_snapshot(report, report_type=args.report_type)
    calibration = report.get('calibration') if isinstance(report.get('calibration'), dict) else {}
    blended_calibration = (
        calibration.get('blended_prob')
        if isinstance(calibration.get('blended_prob'), dict)
        else {}
    )
    selection_bias = report.get('selection_bias') if isinstance(report.get('selection_bias'), dict) else {}
    blended_selection_bias = (
        selection_bias.get('blended_prob')
        if isinstance(selection_bias.get('blended_prob'), dict)
        else {}
    )
    print(
        'Evaluation summary: '
        f'report_type={snapshot.report_type} '
        f'window={snapshot.window_from.isoformat()}..{snapshot.window_to.isoformat()} '
        f"picks={overall['picks']} "
        f"hit_rate={overall['hit_rate']:.2%} "
        f"roi={overall['roi_pct']:.2f}% "
        f"profit={overall['total_profit_units']:.2f}u "
        f"avg_clv={overall['avg_clv_proxy_pct']:.2f}% "
        f"clv_samples={overall['clv_samples']} "
        f"calibration_ece={float(blended_calibration.get('ece', 0.0)):.4f} "
        f"all_samples={int(blended_selection_bias.get('all_samples', 0) or 0)} "
        f"coverage={float(blended_selection_bias.get('sample_coverage_pct', 0.0)):.2f}%"
    )
    if saved_report_id is not None:
        if reused_report:
            print(f'Evaluation report reused from DB with id={saved_report_id}')
        else:
            print(f'Evaluation report saved in DB with id={saved_report_id}')

    if args.output_json:
        output_path = Path(args.output_json)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(report, indent=2), encoding='utf-8')
        print(f'Report written to: {output_path}')
    elif not args.output_md:
        print(json.dumps(report, indent=2))

    if args.output_md:
        md_path = Path(args.output_md)
        md_path.parent.mkdir(parents=True, exist_ok=True)
        md_path.write_text(_render_markdown(report), encoding='utf-8')
        print(f'Markdown summary written to: {md_path}')

    return 0


if __name__ == '__main__':
    raise SystemExit(main())
