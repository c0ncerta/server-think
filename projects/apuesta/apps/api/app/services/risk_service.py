"""Risk management and staking engine.

Enhances Kelly Criterion with uncertainty adjustment, exposure caps,
and correlation reduction for same-match picks.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from app.services.common import fractional_kelly


@dataclass(slots=True)
class RiskResult:
    """Result of risk-adjusted staking computation."""
    kelly_raw: float           # Raw fractional Kelly
    kelly_adjusted: float      # After uncertainty adjustment
    kelly_capped: float        # After per-match/market/comp caps
    stake_units: float         # Final stake in bankroll units
    market_structure_penalty: float  # 0-1 penalty applied before capping
    cap_active: bool           # True if any cap was triggered
    cap_reasons: list[str]     # Which caps were triggered


def adjusted_kelly(
    p: float,
    odds: float,
    *,
    frac: float = 0.25,
    cap: float = 0.02,
    uncertainty: float = 0.0,
) -> float:
    """Kelly fraction adjusted by uncertainty score.

    Higher uncertainty → lower stake.
    At uncertainty=1.0, stake is reduced to 0.
    """
    base_kelly = fractional_kelly(p, odds, frac=frac, cap=cap)
    # Scale by (1 - uncertainty), but never below 0
    reduction = max(0.0, 1.0 - uncertainty)
    return base_kelly * reduction


def compute_risk_adjusted_stake(
    *,
    p: float,
    odds: float,
    bankroll_units: float,
    uncertainty_score: float,
    kelly_frac: float = 0.25,
    kelly_cap: float = 0.02,
    cap_per_match: float = 0.05,
    cap_per_market: float = 0.10,
    cap_per_competition: float = 0.20,
    # Current exposure context
    current_match_exposure: float = 0.0,   # existing exposure on this match
    current_market_exposure: float = 0.0,   # existing exposure on this market type
    current_competition_exposure: float = 0.0,  # existing exposure on this competition
    max_total_exposure: float = 0.30,
    current_total_exposure: float = 0.0,
    # Correlation
    same_match_pick_count: int = 1,
    # Market structure quality penalty (e.g. degraded 1X2 coverage/fallback)
    market_structure_penalty: float = 0.0,
) -> RiskResult:
    """Full risk-adjusted stake computation.

    1. Base Kelly (fractional with cap)
    2. Adjust for uncertainty
    3. Reduce for correlation (multiple picks on same match)
    4. Enforce per-match, per-market, per-competition caps
    5. Enforce total exposure cap
    """
    cap_reasons: list[str] = []

    # Step 1: Base fractional Kelly
    kelly_raw = fractional_kelly(p, odds, frac=kelly_frac, cap=kelly_cap)

    # Step 2: Uncertainty adjustment
    kelly_adj = adjusted_kelly(p, odds, frac=kelly_frac, cap=kelly_cap, uncertainty=uncertainty_score)

    # Step 3: Market structure penalty
    if market_structure_penalty > 0:
        structure_factor = max(0.0, 1.0 - market_structure_penalty)
        kelly_adj *= structure_factor
        cap_reasons.append(
            f'Market structure penalty: -{market_structure_penalty:.0%} (×{structure_factor:.2f})'
        )

    # Step 4: Correlation reduction
    if same_match_pick_count > 1:
        correlation_factor = 1.0 / math.sqrt(same_match_pick_count)
        kelly_adj *= correlation_factor
        cap_reasons.append(f'Correlation: /{same_match_pick_count} picks on same match → ×{correlation_factor:.2f}')

    kelly_capped = kelly_adj

    # Step 5: Per-match cap
    remaining_match = max(0.0, cap_per_match - current_match_exposure)
    if kelly_capped > remaining_match:
        kelly_capped = remaining_match
        cap_reasons.append(f'Per-match cap: {cap_per_match:.0%} (exposure: {current_match_exposure:.2%})')

    # Step 6: Per-market cap
    remaining_market = max(0.0, cap_per_market - current_market_exposure)
    if kelly_capped > remaining_market:
        kelly_capped = remaining_market
        cap_reasons.append(f'Per-market cap: {cap_per_market:.0%} (exposure: {current_market_exposure:.2%})')

    # Step 7: Per-competition cap
    remaining_comp = max(0.0, cap_per_competition - current_competition_exposure)
    if kelly_capped > remaining_comp:
        kelly_capped = remaining_comp
        cap_reasons.append(f'Per-competition cap: {cap_per_competition:.0%} (exposure: {current_competition_exposure:.2%})')

    # Step 8: Total exposure cap
    remaining_total = max(0.0, max_total_exposure - current_total_exposure)
    if kelly_capped > remaining_total:
        kelly_capped = remaining_total
        cap_reasons.append(f'Total exposure cap: {max_total_exposure:.0%} (total: {current_total_exposure:.2%})')

    # Final stake
    kelly_capped = max(0.0, kelly_capped)
    stake_units = round(bankroll_units * kelly_capped, 2)

    return RiskResult(
        kelly_raw=round(kelly_raw, 6),
        kelly_adjusted=round(kelly_adj, 6),
        kelly_capped=round(kelly_capped, 6),
        stake_units=stake_units,
        market_structure_penalty=round(max(0.0, market_structure_penalty), 4),
        cap_active=len(cap_reasons) > 0,
        cap_reasons=cap_reasons,
    )
