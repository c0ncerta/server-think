"""Robust composite filter for value bet selection.

Replaces the simple EV>0 + edge>=3% with a multi-factor scoring system
that incorporates data quality, market consensus, and staleness.
"""
from __future__ import annotations

from dataclasses import dataclass

from app.services.pricing_service import PricingResult


@dataclass(slots=True)
class FilterResult:
    """Result of the composite filter evaluation."""
    passes: bool
    composite_score: float    # 0-1, higher = better opportunity
    skip_reasons: list[str]   # why rejected (empty if passes)
    risk_flags: list[str]     # warnings even if passes
    structure_penalty: float = 0.0  # 0-1 penalty applied for market structure degradation


def evaluate_filter(
    pricing: PricingResult,
    *,
    min_blended_edge: float = 0.02,
    min_data_quality: float = 0.15,
    min_mapping_confidence: float = 0.1,
    min_source_completeness: float = 0.15,
    stale_hours: float = 12.0,
    reject_stale_single_book: bool = False,
    max_model_market_divergence: float = 0.15,
) -> FilterResult:
    """Apply composite filter to a pricing result.

    Hard reject gates (any one blocks):
      - ev_blended <= 0
      - blended_edge < min_blended_edge
      - data_quality_score < min_data_quality
      - stale_odds_flag == True and no fresh alternative (configurable)
      - model_prob and consensus_prob disagree by >divergence in opposite directions
      - for 1X2, market coverage is too degraded for a marginal edge

    If passes all gates, computes composite score from weighted signals.
    """
    skip_reasons: list[str] = []
    risk_flags: list[str] = []

    # --- Hard reject gates ---

    if pricing.best_available_odds is None:
        skip_reasons.append('No odds available')
        return FilterResult(
            passes=False,
            composite_score=0.0,
            skip_reasons=skip_reasons,
            risk_flags=risk_flags,
            structure_penalty=0.0,
        )

    if pricing.ev_blended <= 0:
        skip_reasons.append(f'Negative blended EV ({pricing.ev_blended:.2%})')

    if pricing.blended_edge < min_blended_edge:
        skip_reasons.append(f'Blended edge too low ({pricing.blended_edge:.2%} < {min_blended_edge:.0%})')

    if pricing.data_quality_score < min_data_quality:
        skip_reasons.append(f'Data quality too low ({pricing.data_quality_score:.2f} < {min_data_quality})')
    if pricing.mapping_confidence < min_mapping_confidence:
        skip_reasons.append(
            f'Mapping confidence too low ({pricing.mapping_confidence:.2f} < {min_mapping_confidence})'
        )
    if pricing.source_completeness < min_source_completeness:
        skip_reasons.append(
            f'Source completeness too low ({pricing.source_completeness:.2f} < {min_source_completeness})'
        )

    if pricing.stale_odds_flag:
        risk_flags.append(f'Odds may be stale (>{stale_hours:.0f}h)')
        if pricing.num_bookmakers <= 1:
            if reject_stale_single_book:
                skip_reasons.append('Stale odds with single bookmaker')
            else:
                risk_flags.append('Single bookmaker with stale odds — reduced confidence')

    # Model vs consensus divergence check
    if pricing.consensus_prob is not None:
        divergence = pricing.model_prob - pricing.consensus_prob
        if abs(divergence) > max_model_market_divergence:
            # Only reject if they disagree on which side has value
            model_favors = pricing.model_prob > (1.0 / pricing.best_available_odds if pricing.best_available_odds > 1 else 0.5)
            consensus_favors = pricing.consensus_prob > (1.0 / pricing.best_available_odds if pricing.best_available_odds > 1 else 0.5)
            if model_favors != consensus_favors:
                skip_reasons.append(
                    f'Model/consensus diverge oppositely ({abs(divergence):.1%} > {max_model_market_divergence:.0%})'
                )
            else:
                risk_flags.append(f'Model/consensus differ by {abs(divergence):.1%}')

    structure_penalty = 0.0
    if pricing.market_key == 'MATCH_RESULT':
        structure_penalty, structure_skips, structure_flags = _evaluate_match_result_structure(
            pricing,
            min_blended_edge=min_blended_edge,
        )
        skip_reasons.extend(structure_skips)
        risk_flags.extend(structure_flags)

    if skip_reasons:
        return FilterResult(
            passes=False,
            composite_score=0.0,
            skip_reasons=skip_reasons,
            risk_flags=risk_flags,
            structure_penalty=round(structure_penalty, 4),
        )

    # --- Composite score ---
    composite = _compute_composite_score(pricing)
    if structure_penalty > 0:
        composite = max(0.0, composite - structure_penalty)
        risk_flags.append(f'1X2 structure penalty applied (-{structure_penalty:.2f})')

    # Additional risk flags
    if pricing.uncertainty_score > 0.6:
        risk_flags.append(f'High uncertainty ({pricing.uncertainty_score:.2f})')
    if pricing.num_bookmakers == 1:
        risk_flags.append('Single bookmaker — limited confirmation')
    if pricing.data_quality_score < 0.5:
        risk_flags.append('Moderate data quality')
    if pricing.mapping_confidence < 0.6:
        risk_flags.append('Low mapping confidence')
    if pricing.source_completeness < 0.6:
        risk_flags.append('Incomplete source coverage')

    return FilterResult(
        passes=True,
        composite_score=round(composite, 4),
        skip_reasons=[],
        risk_flags=risk_flags,
        structure_penalty=round(structure_penalty, 4),
    )


def _compute_composite_score(pricing: PricingResult) -> float:
    """Compute 0-1 composite score from pricing signals."""
    # Normalize each component to 0-1

    # Blended edge: typically 2-15%, map 2%→0, 12%→1
    edge_norm = min(1.0, max(0.0, (pricing.blended_edge - 0.02) / 0.10))

    # EV blended: typically 0-30%, map 0→0, 25%→1
    ev_norm = min(1.0, max(0.0, pricing.ev_blended / 0.25))

    # Mispricing: already 0-1
    mispricing_norm = pricing.mispricing_score

    # Data quality: already 0-1
    dq_norm = pricing.data_quality_score
    map_norm = pricing.mapping_confidence
    source_norm = pricing.source_completeness

    # Book count: 1→0.2, 2→0.5, 3+→1.0
    if pricing.num_bookmakers >= 3:
        book_norm = 1.0
    elif pricing.num_bookmakers == 2:
        book_norm = 0.5
    else:
        book_norm = 0.2

    # Freshness (inverse of staleness)
    freshness_norm = 0.0 if pricing.stale_odds_flag else 1.0

    # Weighted sum
    composite = (
        0.22 * edge_norm +
        0.16 * ev_norm +
        0.14 * mispricing_norm +
        0.14 * dq_norm +
        0.08 * map_norm +
        0.06 * source_norm +
        0.10 * book_norm +
        0.10 * freshness_norm
    )

    return min(1.0, composite)


def _evaluate_match_result_structure(
    pricing: PricingResult,
    *,
    min_blended_edge: float,
) -> tuple[float, list[str], list[str]]:
    """Return (penalty, skip_reasons, risk_flags) for 1X2 market structure quality."""
    penalty = 0.0
    skip_reasons: list[str] = []
    risk_flags: list[str] = []

    if pricing.consensus_method == 'three_way_no_vig':
        pass
    elif pricing.consensus_method == 'three_way_no_vig_with_implied_fallback':
        penalty += 0.06
        risk_flags.append('1X2 consensus uses partial implied fallback')
    elif pricing.consensus_method == 'implied':
        penalty += 0.12
        risk_flags.append('1X2 consensus uses implied fallback')
    else:
        penalty += 0.18
        skip_reasons.append('No reliable 1X2 consensus method')

    if pricing.market_reference_method == 'three_way_no_vig':
        pass
    elif pricing.market_reference_method == 'implied':
        penalty += 0.04
        risk_flags.append('1X2 market reference uses implied fallback')
    elif pricing.market_reference_method == 'none':
        penalty += 0.08
        risk_flags.append('1X2 market reference unavailable')

    if pricing.incomplete_market_bookmakers > 0:
        incomplete_penalty = min(0.12, 0.03 * pricing.incomplete_market_bookmakers)
        penalty += incomplete_penalty
        risk_flags.append(f'1X2 incomplete books: {pricing.incomplete_market_bookmakers}')

    if penalty >= 0.18 and pricing.blended_edge < (min_blended_edge + 0.015):
        skip_reasons.append(f'1X2 coverage too weak for marginal edge ({pricing.blended_edge:.2%})')

    return penalty, skip_reasons, risk_flags
