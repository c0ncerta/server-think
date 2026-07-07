"""Fair odds and repricing engine — produces full pricing breakdown per selection.

Combines model probabilities with market consensus to identify real mispricing.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import logging
from typing import Literal

from sqlalchemy import case, select
from sqlalchemy.orm import Session

from app.core.settings import Settings, get_settings
from app.models import OddsManual, OddsSnapshot
from app.services.market_catalog_service import build_market_catalog
from app.services.models.base import DataQualityInfo
from app.services.common import MatchProbabilities, no_vig_from_two_sides

logger = logging.getLogger(__name__)

_ODDS_SOURCE_PRIORITY = {
    'odds-api.io': 3,
    'the-odds-api.com': 2,
    'oddspapi.com': 1,
}


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------

@dataclass(slots=True)
class PricingResult:
    """Full pricing breakdown for a single selection."""
    market_key: str
    selection: str
    line: float | None

    # Model-derived
    model_prob: float
    model_fair_odds: float

    # Market-derived (None if no odds available)
    market_prob_no_vig: float | None
    market_fair_odds: float | None

    # Best available odds across all bookmakers
    best_available_odds: float | None
    best_bookmaker: str | None

    # Consensus across bookmakers
    consensus_prob: float | None
    consensus_fair_odds: float | None
    num_bookmakers: int

    # Blended (model + consensus)
    blended_prob: float
    blended_fair_odds: float

    # Edges
    raw_edge: float          # model_prob - 1/best_odds
    blended_edge: float      # blended_prob - 1/best_odds

    # Expected values
    ev_model: float          # model_prob * best_odds - 1
    ev_blended: float        # blended_prob * best_odds - 1

    # Scores & flags
    mispricing_score: float  # 0-1, how far best_odds is from consensus
    uncertainty_score: float # 0-1, based on data quality + model/market disagreement
    stale_odds_flag: bool    # True if latest snapshot >4h old
    data_quality_score: float
    odds_age_minutes: float | None = None  # minutes since latest odds capture
    mapping_confidence: float = 0.5
    source_completeness: float = 0.5
    sample_home: int = 0
    sample_away: int = 0
    sample_min: int = 0
    has_xg: bool = True
    shrinkage_applied: bool = False
    xg_fallback_applied: bool = False
    goal_feature_quality: str = 'UNKNOWN'
    odds_source_mix: str = 'none'
    manual_bookmakers: int = 0
    api_bookmakers: int = 0
    market_reference_method: str = 'none'
    consensus_method: str = 'none'
    incomplete_market_bookmakers: int = 0

    # Explanation
    rationale: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Consensus computation
# ---------------------------------------------------------------------------

@dataclass(slots=True)
class BookmakerOddsInfo:
    """Odds info for a single bookmaker for a given match+market pair."""
    bookmaker: str
    odds: float
    captured_at: datetime
    source: Literal['manual', 'api'] = 'api'


_MATCH_RESULT_SELECTIONS: tuple[str, str, str] = ('HOME', 'DRAW', 'AWAY')


def _summarize_source_mix(odds_infos: list[BookmakerOddsInfo]) -> tuple[str, int, int]:
    """Return (source_mix, manual_count, api_count) for this selection."""
    manual_books = {info.bookmaker for info in odds_infos if info.source == 'manual'}
    api_books = {info.bookmaker for info in odds_infos if info.source == 'api'}
    manual_count = len(manual_books)
    api_count = len(api_books)

    if manual_count and api_count:
        return 'mixed', manual_count, api_count
    if manual_count:
        return 'manual_only', manual_count, 0
    if api_count:
        return 'api_only', 0, api_count
    return 'none', 0, 0


def classify_pricing_input_markets(
    all_bookmaker_odds: dict[tuple[str, str], list[BookmakerOddsInfo]],
    *,
    settings: Settings | None = None,
    readiness_evidence: dict[str, dict[str, int]] | None = None,
) -> dict[str, list[str]]:
    """Classify market keys present in pricing inputs vs market-catalog activation."""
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

    seen_keys = {market_key.strip().upper() for market_key, _ in all_bookmaker_odds.keys() if market_key.strip()}
    disabled_markets: list[str] = []
    unknown_markets: list[str] = []
    for market_key in sorted(seen_keys):
        item = by_key.get(market_key)
        if item is None:
            unknown_markets.append(market_key)
            continue
        if not bool(item.get('enabled')):
            disabled_markets.append(market_key)

    return {
        'disabled_markets': disabled_markets,
        'unknown_markets': unknown_markets,
    }


def get_all_bookmaker_odds_for_matches(
    db: Session,
    *,
    match_ids: list[int],
    cutoff_by_match: dict[int, datetime] | None = None,
) -> dict[int, dict[tuple[str, str], list[BookmakerOddsInfo]]]:
    """Fetch latest odds from ALL bookmakers for consensus.

    Returns: {match_id: {(market_key, selection): [BookmakerOddsInfo, ...]}}
    """
    if not match_ids:
        return {}

    results: dict[int, dict[tuple[str, str], list[BookmakerOddsInfo]]] = {
        mid: {} for mid in match_ids
    }

    rows = list(db.scalars(
        select(OddsSnapshot)
        .where(OddsSnapshot.match_id.in_(match_ids))
        .order_by(
            OddsSnapshot.match_id,
            OddsSnapshot.market_key,
            OddsSnapshot.selection,
            OddsSnapshot.bookmaker,
            OddsSnapshot.captured_at.desc(),
            case(
                *(
                    (OddsSnapshot.source == source, priority)
                    for source, priority in _ODDS_SOURCE_PRIORITY.items()
                ),
                else_=0,
            ).desc(),
            OddsSnapshot.id.desc(),
        )
    ).all())

    # Keep only the latest per (match, market, selection, bookmaker)
    seen: set[tuple[int, str, str, str]] = set()
    for row in rows:
        cutoff = cutoff_by_match.get(row.match_id) if cutoff_by_match else None
        if cutoff and row.captured_at > cutoff:
            continue
        key = (row.match_id, row.market_key, row.selection, row.bookmaker)
        if key not in seen:
            seen.add(key)
            mkt_sel = (row.market_key, row.selection)
            if mkt_sel not in results[row.match_id]:
                results[row.match_id][mkt_sel] = []
            results[row.match_id][mkt_sel].append(
                BookmakerOddsInfo(
                    bookmaker=row.bookmaker,
                    odds=float(row.odds_decimal),
                    captured_at=row.captured_at,
                    source='api',
                )
            )

    # Merge latest manual odds (manual takes precedence over API for same bookmaker key).
    manual_rows = list(db.scalars(
        select(OddsManual)
        .where(OddsManual.match_id.in_(match_ids))
        .order_by(
            OddsManual.match_id,
            OddsManual.market_key,
            OddsManual.selection,
            OddsManual.bookmaker,
            OddsManual.entered_at.desc(),
        )
    ).all())

    seen_manual: set[tuple[int, str, str, str]] = set()
    for row in manual_rows:
        cutoff = cutoff_by_match.get(row.match_id) if cutoff_by_match else None
        if cutoff and row.entered_at > cutoff:
            continue
        key = (row.match_id, row.market_key, row.selection, row.bookmaker)
        if key in seen_manual:
            continue
        seen_manual.add(key)

        mkt_sel = (row.market_key, row.selection)
        bucket = results[row.match_id].setdefault(mkt_sel, [])
        bucket = [info for info in bucket if info.bookmaker != row.bookmaker]
        bucket.append(
            BookmakerOddsInfo(
                bookmaker=row.bookmaker,
                odds=float(row.odds_decimal),
                captured_at=row.entered_at,
                source='manual',
            )
        )
        results[row.match_id][mkt_sel] = bucket

    return results


def _compute_no_vig_multiway_probs(
    odds_by_selection: dict[str, float],
) -> dict[str, float] | None:
    """Convert multi-way bookmaker odds into no-vig probabilities."""
    valid = {sel: odds for sel, odds in odds_by_selection.items() if odds > 1}
    if len(valid) < 2:
        return None

    inv_total = sum(1.0 / odds for odds in valid.values())
    if inv_total <= 0:
        return None

    return {sel: (1.0 / odds) / inv_total for sel, odds in valid.items()}


def _build_bookmaker_market_view(
    market_odds_infos: dict[str, list[BookmakerOddsInfo]],
) -> dict[str, dict[str, float]]:
    """Build {bookmaker: {selection: odds}} for a full market."""
    by_bookmaker: dict[str, dict[str, float]] = {}
    for selection, infos in market_odds_infos.items():
        for info in infos:
            by_bookmaker.setdefault(info.bookmaker, {})[selection] = info.odds
    return by_bookmaker


def _count_incomplete_match_result_books(
    market_odds_infos: dict[str, list[BookmakerOddsInfo]],
) -> int:
    """Count bookmakers that do not have all HOME/DRAW/AWAY prices."""
    by_bookmaker = _build_bookmaker_market_view(market_odds_infos)
    return sum(
        1
        for market in by_bookmaker.values()
        if not all(market.get(sel, 0) > 1 for sel in _MATCH_RESULT_SELECTIONS)
    )


def _compute_match_result_market_prob(
    *,
    selection: str,
    best_bookmaker: str | None,
    market_odds_infos: dict[str, list[BookmakerOddsInfo]],
) -> tuple[float | None, str]:
    """No-vig market probability for 1X2 using all three outcomes from best book."""
    if not best_bookmaker or selection not in _MATCH_RESULT_SELECTIONS:
        return None, 'none'

    by_bookmaker = _build_bookmaker_market_view(market_odds_infos)
    best_market = by_bookmaker.get(best_bookmaker)
    if not best_market:
        return None, 'none'

    if all(best_market.get(sel, 0) > 1 for sel in _MATCH_RESULT_SELECTIONS):
        probs = _compute_no_vig_multiway_probs({
            sel: best_market[sel] for sel in _MATCH_RESULT_SELECTIONS
        })
        if probs and selection in probs:
            return probs[selection], 'three_way_no_vig'

    odds = best_market.get(selection)
    if odds and odds > 1:
        return 1.0 / odds, 'implied'
    return None, 'none'


def _compute_match_result_consensus_prob(
    *,
    selection: str,
    market_odds_infos: dict[str, list[BookmakerOddsInfo]],
) -> tuple[float | None, int, str]:
    """Consensus probability for 1X2, using three-way no-vig when possible."""
    if selection not in _MATCH_RESULT_SELECTIONS:
        return None, 0, 'none'

    by_bookmaker = _build_bookmaker_market_view(market_odds_infos)
    if not by_bookmaker:
        return None, 0, 'none'

    probs: list[float] = []
    from_three_way = 0
    from_implied = 0
    for market in by_bookmaker.values():
        if all(market.get(sel, 0) > 1 for sel in _MATCH_RESULT_SELECTIONS):
            no_vig = _compute_no_vig_multiway_probs({
                sel: market[sel] for sel in _MATCH_RESULT_SELECTIONS
            })
            if no_vig and selection in no_vig:
                probs.append(no_vig[selection])
                from_three_way += 1
                continue

        odds = market.get(selection)
        if odds and odds > 1:
            probs.append(1.0 / odds)
            from_implied += 1

    if not probs:
        return None, 0, 'none'

    if from_three_way and from_implied:
        method = 'three_way_no_vig_with_implied_fallback'
    elif from_three_way:
        method = 'three_way_no_vig'
    else:
        method = 'implied'

    return sum(probs) / len(probs), len(probs), method


def compute_consensus_prob(
    odds_list: list[BookmakerOddsInfo],
    counter_odds_list: list[BookmakerOddsInfo] | None = None,
) -> tuple[float | None, int]:
    """Compute consensus probability from multiple bookmaker odds.

    If counter_odds_list is provided, removes vig per pair.
    Otherwise uses raw implied probabilities (less accurate).

    Returns (consensus_prob, num_bookmakers).
    """
    if not odds_list:
        return None, 0

    probs: list[float] = []

    if counter_odds_list:
        # Match bookmakers for paired vig removal
        counter_map = {o.bookmaker: o.odds for o in counter_odds_list}
        for info in odds_list:
            counter_odds = counter_map.get(info.bookmaker)
            if counter_odds and counter_odds > 1 and info.odds > 1:
                p_this, _ = no_vig_from_two_sides(info.odds, counter_odds)
                probs.append(p_this)
            elif info.odds > 1:
                probs.append(1.0 / info.odds)
    else:
        for info in odds_list:
            if info.odds > 1:
                probs.append(1.0 / info.odds)

    if not probs:
        return None, 0

    return sum(probs) / len(probs), len(probs)


# ---------------------------------------------------------------------------
# Pricing computation
# ---------------------------------------------------------------------------

def _compute_mispricing_score(
    best_odds: float,
    consensus_fair_odds: float | None,
) -> float:
    """0-1 score: how far the best available odds deviate from consensus."""
    if consensus_fair_odds is None or consensus_fair_odds <= 1 or best_odds <= 1:
        return 0.0
    # Ratio of deviation: if best_odds is much higher than consensus, mispricing is high
    ratio = best_odds / consensus_fair_odds
    if ratio <= 1.0:
        return 0.0
    # Map ratio 1.0-1.2 → 0.0-1.0 (20% above consensus = max mispricing)
    return min(1.0, (ratio - 1.0) / 0.20)


def _compute_uncertainty_score(
    data_quality: float,
    model_prob: float,
    consensus_prob: float | None,
    num_bookmakers: int,
) -> float:
    """0-1 score: overall uncertainty of the signal (higher = more uncertain)."""
    # Data quality contributes (inverted: low quality = high uncertainty)
    quality_component = 1.0 - data_quality

    # Model/market disagreement
    if consensus_prob is not None:
        disagreement = abs(model_prob - consensus_prob)
        disagree_component = min(1.0, disagreement / 0.15)  # 0.15 gap = max disagreement
    else:
        disagree_component = 0.5  # No market data = moderate uncertainty

    # Book count (more books = less uncertainty)
    if num_bookmakers >= 3:
        book_component = 0.0
    elif num_bookmakers == 2:
        book_component = 0.15
    elif num_bookmakers == 1:
        book_component = 0.3
    else:
        book_component = 0.5

    return min(1.0, 0.4 * quality_component + 0.35 * disagree_component + 0.25 * book_component)


def compute_pricing_for_selection(
    *,
    market_key: str,
    selection: str,
    line: float | None,
    model_prob: float,
    data_quality: DataQualityInfo,
    odds_infos: list[BookmakerOddsInfo],
    counter_odds_infos: list[BookmakerOddsInfo] | None = None,
    market_odds_infos: dict[str, list[BookmakerOddsInfo]] | None = None,
    stale_hours: float = 4.0,
) -> PricingResult:
    """Produce full pricing breakdown for one selection."""
    now = datetime.now(timezone.utc)
    rationale: list[str] = []
    source_mix, manual_books, api_books = _summarize_source_mix(odds_infos)

    # Model fair odds
    model_fair_odds = 1.0 / model_prob if model_prob > 0 else 999.0

    # Best available odds
    if odds_infos:
        manual_infos = [info for info in odds_infos if info.source == 'manual']
        if manual_infos:
            # Business rule: manual odds take priority over API odds.
            best_info = max(manual_infos, key=lambda x: x.captured_at)
            rationale.append('Manual odds prioritized over API odds')
            latest_time = max(o.captured_at for o in manual_infos)
        else:
            best_info = max(odds_infos, key=lambda x: x.odds)
            latest_time = max(o.captured_at for o in odds_infos)

        best_available_odds = best_info.odds
        best_bookmaker = best_info.bookmaker
        # Staleness check
        stale = (now - latest_time) > timedelta(hours=stale_hours)
        odds_age_min = round((now - latest_time).total_seconds() / 60, 1)
    else:
        best_available_odds = None
        best_bookmaker = None
        stale = True
        odds_age_min = None

    # Market probability reference (no-vig where possible).
    market_prob_no_vig: float | None = None
    market_reference_method = 'none'
    consensus_method = 'none'
    incomplete_market_bookmakers = 0
    if market_key == 'MATCH_RESULT' and market_odds_infos:
        incomplete_market_bookmakers = _count_incomplete_match_result_books(market_odds_infos)
        market_prob_no_vig, market_reference_method = _compute_match_result_market_prob(
            selection=selection,
            best_bookmaker=best_bookmaker,
            market_odds_infos=market_odds_infos,
        )
        if market_reference_method == 'three_way_no_vig':
            rationale.append('1X2 market reference uses three-way no-vig repricing')
        elif market_reference_method == 'implied':
            rationale.append('1X2 market reference fell back to implied probability')

    if market_prob_no_vig is None:
        if odds_infos and counter_odds_infos:
            best_counter = None
            for co in counter_odds_infos:
                if co.bookmaker == best_bookmaker:
                    best_counter = co.odds
                    break
            if best_counter and best_counter > 1 and best_available_odds and best_available_odds > 1:
                market_p_nv, _ = no_vig_from_two_sides(best_available_odds, best_counter)
                market_prob_no_vig = market_p_nv
                market_reference_method = 'two_way_no_vig'
            else:
                market_prob_no_vig = 1.0 / best_available_odds if best_available_odds and best_available_odds > 1 else None
                market_reference_method = 'implied' if market_prob_no_vig is not None else 'none'
        elif best_available_odds and best_available_odds > 1:
            market_prob_no_vig = 1.0 / best_available_odds
            market_reference_method = 'implied'
        else:
            market_prob_no_vig = None
            market_reference_method = 'none'

    market_fair_odds = 1.0 / market_prob_no_vig if market_prob_no_vig and market_prob_no_vig > 0 else None

    # Consensus
    consensus_prob: float | None = None
    num_books = 0
    if market_key == 'MATCH_RESULT' and market_odds_infos:
        consensus_prob, num_books, consensus_method = _compute_match_result_consensus_prob(
            selection=selection,
            market_odds_infos=market_odds_infos,
        )
        if consensus_method == 'three_way_no_vig':
            rationale.append('1X2 consensus uses three-way no-vig where available')
        elif consensus_method == 'three_way_no_vig_with_implied_fallback':
            rationale.append('1X2 consensus mixes three-way no-vig and implied fallback')
        elif consensus_method == 'implied':
            rationale.append('1X2 consensus uses implied fallback (incomplete books)')

    if consensus_prob is None:
        consensus_prob, num_books = compute_consensus_prob(odds_infos, counter_odds_infos)
        if consensus_prob is not None:
            consensus_method = 'two_way_no_vig' if counter_odds_infos else 'implied'
        else:
            consensus_method = 'none'
    consensus_fair_odds = 1.0 / consensus_prob if consensus_prob and consensus_prob > 0 else None

    # Blended probability (weighted mix of model + consensus)
    dq = data_quality.quality_score
    if consensus_prob is not None:
        # Higher data quality → more weight to model
        w_model = 0.3 + 0.4 * dq  # 0.3 to 0.7
        blended_prob = w_model * model_prob + (1 - w_model) * consensus_prob
        rationale.append(f'Blend: {w_model:.0%} model + {1-w_model:.0%} consensus (dq={dq:.2f})')
    else:
        blended_prob = model_prob
        rationale.append('No consensus available — using model prob only')

    blended_fair_odds = 1.0 / blended_prob if blended_prob > 0 else 999.0

    # Edges
    if best_available_odds and best_available_odds > 1:
        implied = 1.0 / best_available_odds
        raw_edge = model_prob - implied
        blended_edge = blended_prob - implied
        ev_model = model_prob * best_available_odds - 1
        ev_blended = blended_prob * best_available_odds - 1
    else:
        raw_edge = 0.0
        blended_edge = 0.0
        ev_model = -1.0
        ev_blended = -1.0

    # Scores
    mispricing = _compute_mispricing_score(best_available_odds or 0, consensus_fair_odds)
    uncertainty = _compute_uncertainty_score(dq, model_prob, consensus_prob, num_books)

    # Build rationale
    if raw_edge > 0:
        rationale.append(f'Model edge: {raw_edge:.1%}')
    if blended_edge > 0 and blended_edge != raw_edge:
        rationale.append(f'Blended edge: {blended_edge:.1%}')
    if mispricing > 0.3:
        rationale.append(f'Market mispricing detected (score={mispricing:.2f})')
    if stale:
        rationale.append('⚠ Odds may be stale (>4h)')
    if data_quality.shrinkage_applied:
        rationale.append('Data sparse — shrinkage applied')
    if not data_quality.has_xg:
        rationale.append('Missing xG — using league average fallback')
    if data_quality.goal_feature_quality != 'FULL_XG':
        rationale.append(f'Goal feature quality marker: {data_quality.goal_feature_quality}')
    if data_quality.mapping_confidence < 0.5:
        rationale.append(f'Low mapping confidence ({data_quality.mapping_confidence:.2f})')
    if data_quality.source_completeness < 0.6:
        rationale.append(f'Low source completeness ({data_quality.source_completeness:.2f})')
    if num_books == 1:
        rationale.append('Only 1 bookmaker — limited consensus')
    if source_mix == 'mixed':
        rationale.append(f'Mixed manual/API odds ({manual_books} manual, {api_books} API)')
    if incomplete_market_bookmakers > 0:
        rationale.append(f'1X2 incomplete books detected ({incomplete_market_bookmakers})')

    if raw_edge > 0 and mispricing > 0.3:
        rationale.insert(0, '🎯 Model + market both signal value')
    elif raw_edge > 0:
        rationale.insert(0, 'Model sees value')
    elif mispricing > 0.3:
        rationale.insert(0, 'Odds outlier from market consensus')

    return PricingResult(
        market_key=market_key,
        selection=selection,
        line=line,
        model_prob=round(model_prob, 4),
        model_fair_odds=round(model_fair_odds, 4),
        market_prob_no_vig=round(market_prob_no_vig, 4) if market_prob_no_vig else None,
        market_fair_odds=round(market_fair_odds, 4) if market_fair_odds else None,
        best_available_odds=round(best_available_odds, 4) if best_available_odds else None,
        best_bookmaker=best_bookmaker,
        consensus_prob=round(consensus_prob, 4) if consensus_prob else None,
        consensus_fair_odds=round(consensus_fair_odds, 4) if consensus_fair_odds else None,
        num_bookmakers=num_books,
        blended_prob=round(blended_prob, 4),
        blended_fair_odds=round(blended_fair_odds, 4),
        raw_edge=round(raw_edge, 4),
        blended_edge=round(blended_edge, 4),
        ev_model=round(ev_model, 4),
        ev_blended=round(ev_blended, 4),
        mispricing_score=round(mispricing, 4),
        uncertainty_score=round(uncertainty, 4),
        stale_odds_flag=stale,
        odds_age_minutes=odds_age_min,
        data_quality_score=round(dq, 4),
        mapping_confidence=round(data_quality.mapping_confidence, 4),
        source_completeness=round(data_quality.source_completeness, 4),
        sample_home=max(0, int(data_quality.sample_home)),
        sample_away=max(0, int(data_quality.sample_away)),
        sample_min=max(0, int(data_quality.sample_min)),
        has_xg=bool(data_quality.has_xg),
        shrinkage_applied=bool(data_quality.shrinkage_applied),
        xg_fallback_applied=bool(data_quality.xg_fallback_applied),
        goal_feature_quality=data_quality.goal_feature_quality,
        odds_source_mix=source_mix,
        manual_bookmakers=manual_books,
        api_bookmakers=api_books,
        market_reference_method=market_reference_method,
        consensus_method=consensus_method,
        incomplete_market_bookmakers=incomplete_market_bookmakers,
        rationale=rationale,
    )


# ---------------------------------------------------------------------------
# Batch: all selections for a match
# ---------------------------------------------------------------------------

def compute_all_pricing_for_match(
    *,
    probs: 'MatchProbabilities',
    data_quality: DataQualityInfo,
    all_bookmaker_odds: dict[tuple[str, str], list[BookmakerOddsInfo]],
    stale_hours: float = 4.0,
) -> list[PricingResult]:
    """Compute pricing for every selection in a match."""

    input_market_diagnostics = classify_pricing_input_markets(all_bookmaker_odds)
    if input_market_diagnostics['disabled_markets'] or input_market_diagnostics['unknown_markets']:
        logger.info(
            'pricing_input_markets_discarded disabled=%s unknown=%s',
            input_market_diagnostics['disabled_markets'],
            input_market_diagnostics['unknown_markets'],
        )

    selectors: list[tuple[str, str, float, float | None]] = []

    # OU lines
    for line_val, ou in probs.ou.items():
        mk = f'OU_{str(line_val).replace(".", "_")}'
        selectors.append((mk, 'OVER', ou.p_over, line_val))
        selectors.append((mk, 'UNDER', ou.p_under, line_val))

    # 1X2
    selectors.append(('MATCH_RESULT', 'HOME', probs.p_home, None))
    selectors.append(('MATCH_RESULT', 'DRAW', probs.p_draw, None))
    selectors.append(('MATCH_RESULT', 'AWAY', probs.p_away, None))

    # BTTS
    selectors.append(('BTTS', 'YES', probs.p_btts_yes, None))
    selectors.append(('BTTS', 'NO', probs.p_btts_no, None))

    # Double Chance
    selectors.append(('DOUBLE_CHANCE', 'HOME_DRAW', probs.p_home_draw, None))
    selectors.append(('DOUBLE_CHANCE', 'DRAW_AWAY', probs.p_draw_away, None))
    selectors.append(('DOUBLE_CHANCE', 'HOME_AWAY', probs.p_home_away, None))

    # Win to Nil
    selectors.append(('WIN_TO_NIL', 'HOME', probs.p_home_win_to_nil, None))
    selectors.append(('WIN_TO_NIL', 'AWAY', probs.p_away_win_to_nil, None))

    # Build counter-selection mapping for vig removal in two-way markets
    counter_map: dict[tuple[str, str], str] = {
        ('OVER', 'UNDER'): 'UNDER',
        ('UNDER', 'OVER'): 'OVER',
        ('YES', 'NO'): 'NO',
        ('NO', 'YES'): 'YES',
        ('HOME', 'AWAY'): 'AWAY',  # for WIN_TO_NIL (safe: MATCH_RESULT has own path)
        ('AWAY', 'HOME'): 'HOME',
    }

    match_result_market_infos: dict[str, list[BookmakerOddsInfo]] = {
        'HOME': all_bookmaker_odds.get(('MATCH_RESULT', 'HOME'), []),
        'DRAW': all_bookmaker_odds.get(('MATCH_RESULT', 'DRAW'), []),
        'AWAY': all_bookmaker_odds.get(('MATCH_RESULT', 'AWAY'), []),
    }

    double_chance_market_infos: dict[str, list[BookmakerOddsInfo]] = {
        'HOME_DRAW': all_bookmaker_odds.get(('DOUBLE_CHANCE', 'HOME_DRAW'), []),
        'DRAW_AWAY': all_bookmaker_odds.get(('DOUBLE_CHANCE', 'DRAW_AWAY'), []),
        'HOME_AWAY': all_bookmaker_odds.get(('DOUBLE_CHANCE', 'HOME_AWAY'), []),
    }

    results: list[PricingResult] = []
    for market_key, selection, model_prob, line in selectors:
        key = (market_key, selection)
        odds_infos = all_bookmaker_odds.get(key, [])

        # Find counter-selection odds for vig removal
        counter_infos: list[BookmakerOddsInfo] | None = None
        market_infos: dict[str, list[BookmakerOddsInfo]] | None = None
        if market_key == 'MATCH_RESULT':
            market_infos = match_result_market_infos
        elif market_key == 'DOUBLE_CHANCE':
            market_infos = double_chance_market_infos
        else:
            counter_sel = None
            for (s1, s2), cs in counter_map.items():
                if s1 == selection:
                    counter_sel = cs
                    break
            counter_key = (market_key, counter_sel) if counter_sel else None
            counter_infos = all_bookmaker_odds.get(counter_key, []) if counter_key else None

        pricing = compute_pricing_for_selection(
            market_key=market_key,
            selection=selection,
            line=line,
            model_prob=model_prob,
            data_quality=data_quality,
            odds_infos=odds_infos,
            counter_odds_infos=counter_infos if counter_infos else None,
            market_odds_infos=market_infos if market_infos else None,
            stale_hours=stale_hours,
        )
        results.append(pricing)

    return results
