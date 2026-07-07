"""Shared pure-math utilities and data types used across multiple services.

This module exists to break circular imports between pricing_service,
valuebet_service, modeling_service, and risk_service.  Every function here
must be a pure function (no DB, no settings, no side effects).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Literal


# ---------------------------------------------------------------------------
# Data classes (shared across services)
# ---------------------------------------------------------------------------

@dataclass(slots=True)
class OUProbs:
    line: float
    p_over: float
    p_under: float


@dataclass(slots=True)
class MatchProbabilities:
    """Full multi-market probability set derived from score matrix."""
    lambda_home: float
    lambda_away: float
    lambda_total: float
    basis: str

    # 1X2
    p_home: float
    p_draw: float
    p_away: float

    # BTTS
    p_btts_yes: float
    p_btts_no: float

    # Double Chance
    p_home_draw: float = 0.0
    p_draw_away: float = 0.0
    p_home_away: float = 0.0

    # Win to Nil
    p_home_win_to_nil: float = 0.0
    p_away_win_to_nil: float = 0.0

    # Over/Under for multiple lines
    ou: dict[float, OUProbs] = field(default_factory=dict)

    # Score matrix (P[home=i][away=j]) — for advanced analysis
    score_matrix: list[list[float]] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Pure math — vig removal
# ---------------------------------------------------------------------------

def no_vig_from_two_sides(over_odds: float, under_odds: float) -> tuple[float, float]:
    """Remove vig from a two-way market and return fair probabilities."""
    implied_over = 1 / over_odds
    implied_under = 1 / under_odds
    total = implied_over + implied_under
    if total <= 0:
        return 0.5, 0.5
    return implied_over / total, implied_under / total


def no_vig_multiway(odds_by_selection: dict[str, float]) -> dict[str, float] | None:
    """Remove vig from a multi-way market (e.g. 1X2).

    Returns {selection: fair_probability} or None if insufficient data.
    """
    valid = {sel: odds for sel, odds in odds_by_selection.items() if odds > 1}
    if len(valid) < 2:
        return None

    inv_total = sum(1.0 / odds for odds in valid.values())
    if inv_total <= 0:
        return None

    return {sel: (1.0 / odds) / inv_total for sel, odds in valid.items()}


# ---------------------------------------------------------------------------
# Pure math — EV / Kelly / edge
# ---------------------------------------------------------------------------

def compute_ev(p: float, odds_decimal: float) -> float:
    """Expected value of a bet at given probability and decimal odds."""
    if odds_decimal <= 1:
        return -1.0
    return p * odds_decimal - 1


def fractional_kelly(p: float, odds: float, *, frac: float = 0.25, cap: float = 0.02) -> float:
    """Fractional Kelly criterion with cap."""
    if odds <= 1:
        return 0.0
    b = odds - 1
    q = 1 - p
    kelly_full = (b * p - q) / b
    return min(cap, max(0.0, frac * kelly_full))


def choose_side(
    ev_over: float,
    ev_under: float,
    edge_over: float,
    edge_under: float,
    *,
    min_edge: float = 0.03,
) -> Literal['OVER', 'UNDER', 'NO_BET']:
    """Determine which side of a two-way market to take."""
    edge_floor = max(0.0, float(min_edge))
    over_ok = ev_over > 0 and edge_over >= edge_floor
    under_ok = ev_under > 0 and edge_under >= edge_floor

    if over_ok and under_ok:
        if ev_over > ev_under:
            return 'OVER'
        if ev_under > ev_over:
            return 'UNDER'
        return 'OVER' if edge_over >= edge_under else 'UNDER'
    if over_ok:
        return 'OVER'
    if under_ok:
        return 'UNDER'
    return 'NO_BET'


# ---------------------------------------------------------------------------
# Pure math — Poisson PMF
# ---------------------------------------------------------------------------

def poisson_pmf(k: int, lam: float) -> float:
    """P(X = k) for Poisson(lambda)."""
    if lam <= 0:
        return 1.0 if k == 0 else 0.0
    return math.exp(-lam) * (lam ** k) / math.factorial(k)


# ---------------------------------------------------------------------------
# Confidence classification
# ---------------------------------------------------------------------------

def confidence_label(
    edge: float,
    probability: float,
    *,
    high_edge: float = 0.035,
    high_prob: float = 0.60,
    medium_edge: float = 0.05,
    medium_prob: float = 0.50,
) -> str:
    """Classify opportunity confidence from blended edge/probability thresholds.

    Strategy:
    - Prioritize lower-variance picks with strong probability and moderate edge.
    - Longshots (probability < 45%) are capped at MEDIUM even with large edge.
    """
    high_edge = max(0.0, float(high_edge))
    medium_edge = max(0.0, float(medium_edge))

    high_prob = min(1.0, max(0.0, float(high_prob)))
    medium_prob = min(1.0, max(0.0, float(medium_prob)))
    probability = min(1.0, max(0.0, float(probability)))

    if probability >= high_prob and edge >= high_edge:
        return 'HIGH'
    if probability < 0.45:
        return 'MEDIUM' if edge >= 0.10 else 'LOW'
    if probability >= medium_prob and edge >= medium_edge:
        return 'MEDIUM'
    return 'LOW'
