"""Tests for the risk management / staking service."""
from __future__ import annotations

import math

from app.services.risk_service import (
    adjusted_kelly,
    compute_risk_adjusted_stake,
)
from app.services.common import fractional_kelly


# --- Adjusted Kelly ---

def test_adjusted_kelly_zero_uncertainty():
    """With uncertainty=0, adjusted Kelly should equal base Kelly."""
    base = fractional_kelly(0.6, 2.0, frac=0.25, cap=0.02)
    adj = adjusted_kelly(0.6, 2.0, frac=0.25, cap=0.02, uncertainty=0.0)
    assert abs(adj - base) < 1e-10


def test_adjusted_kelly_full_uncertainty():
    """With uncertainty=1.0, adjusted Kelly should be 0."""
    adj = adjusted_kelly(0.6, 2.0, frac=0.25, cap=0.02, uncertainty=1.0)
    assert adj == 0.0


def test_adjusted_kelly_reduces_with_uncertainty():
    """Higher uncertainty should reduce the stake."""
    low_u = adjusted_kelly(0.6, 2.0, frac=0.25, cap=0.02, uncertainty=0.2)
    high_u = adjusted_kelly(0.6, 2.0, frac=0.25, cap=0.02, uncertainty=0.5)
    assert low_u > high_u


def test_adjusted_kelly_half_uncertainty():
    """With uncertainty=0.5, stake should be ~50% of base Kelly."""
    base = fractional_kelly(0.6, 2.0, frac=0.25, cap=0.02)
    adj = adjusted_kelly(0.6, 2.0, frac=0.25, cap=0.02, uncertainty=0.5)
    assert abs(adj - base * 0.5) < 1e-10


# --- Risk-adjusted staking ---

def test_cap_per_match():
    """Should not exceed per-match cap."""
    result = compute_risk_adjusted_stake(
        p=0.7, odds=3.0, bankroll_units=1000,
        uncertainty_score=0.0,
        kelly_cap=0.10,   # high cap to ensure it exceeds match cap
        cap_per_match=0.02,
    )
    assert result.kelly_capped <= 0.02
    assert result.cap_active is True


def test_total_exposure_cap():
    """Should not exceed total exposure cap."""
    result = compute_risk_adjusted_stake(
        p=0.7, odds=3.0, bankroll_units=1000,
        uncertainty_score=0.0,
        kelly_cap=0.10,
        max_total_exposure=0.05,
        current_total_exposure=0.04,
    )
    assert result.kelly_capped <= 0.01 + 1e-6  # max 1% remaining
    assert result.cap_active is True


def test_correlation_reduction():
    """Multiple bets on same match should reduce individual stakes."""
    single = compute_risk_adjusted_stake(
        p=0.6, odds=2.0, bankroll_units=1000,
        uncertainty_score=0.0,
        same_match_pick_count=1,
    )
    double = compute_risk_adjusted_stake(
        p=0.6, odds=2.0, bankroll_units=1000,
        uncertainty_score=0.0,
        same_match_pick_count=2,
    )
    # 2 picks → each reduced by 1/sqrt(2)
    assert double.kelly_adjusted < single.kelly_adjusted


def test_correlation_factor_sqrt2():
    """2 picks on same match should reduce by factor 1/sqrt(2)."""
    single = compute_risk_adjusted_stake(
        p=0.6, odds=2.0, bankroll_units=1000,
        uncertainty_score=0.0,
        same_match_pick_count=1,
        kelly_cap=1.0,  # high cap to avoid capping interference
        cap_per_match=1.0,
    )
    double = compute_risk_adjusted_stake(
        p=0.6, odds=2.0, bankroll_units=1000,
        uncertainty_score=0.0,
        same_match_pick_count=2,
        kelly_cap=1.0,
        cap_per_match=1.0,
    )
    expected_ratio = 1.0 / math.sqrt(2)
    actual_ratio = double.kelly_adjusted / single.kelly_adjusted if single.kelly_adjusted > 0 else 0
    assert abs(actual_ratio - expected_ratio) < 1e-4


def test_cap_reasons_populated():
    """Cap reasons should list which caps were triggered."""
    result = compute_risk_adjusted_stake(
        p=0.7, odds=3.0, bankroll_units=1000,
        uncertainty_score=0.0,
        kelly_cap=0.10,
        cap_per_match=0.01,
    )
    assert len(result.cap_reasons) > 0
    assert any('match' in r.lower() for r in result.cap_reasons)


def test_stake_units_calculated():
    """stake_units should equal bankroll * kelly_capped."""
    result = compute_risk_adjusted_stake(
        p=0.6, odds=2.0, bankroll_units=1000,
        uncertainty_score=0.0,
    )
    expected = round(1000 * result.kelly_capped, 2)
    assert abs(result.stake_units - expected) < 0.01
    assert result.market_structure_penalty == 0.0


def test_market_structure_penalty_reduces_stake():
    """Structure penalty should reduce kelly_adjusted/capped stake."""
    base = compute_risk_adjusted_stake(
        p=0.6, odds=2.0, bankroll_units=1000,
        uncertainty_score=0.0,
        market_structure_penalty=0.0,
        kelly_cap=1.0,
        cap_per_match=1.0,
        cap_per_market=1.0,
        cap_per_competition=1.0,
        max_total_exposure=1.0,
    )
    penalized = compute_risk_adjusted_stake(
        p=0.6, odds=2.0, bankroll_units=1000,
        uncertainty_score=0.0,
        market_structure_penalty=0.2,
        kelly_cap=1.0,
        cap_per_match=1.0,
        cap_per_market=1.0,
        cap_per_competition=1.0,
        max_total_exposure=1.0,
    )
    assert penalized.kelly_adjusted < base.kelly_adjusted
    assert penalized.kelly_capped < base.kelly_capped
    assert abs(penalized.market_structure_penalty - 0.2) < 1e-6


def test_market_structure_penalty_reason_added():
    """Structure penalty should be visible in cap reasons for traceability."""
    result = compute_risk_adjusted_stake(
        p=0.6, odds=2.0, bankroll_units=1000,
        uncertainty_score=0.0,
        market_structure_penalty=0.2,
        kelly_cap=1.0,
        cap_per_match=1.0,
        cap_per_market=1.0,
        cap_per_competition=1.0,
        max_total_exposure=1.0,
    )
    assert any('structure penalty' in reason.lower() for reason in result.cap_reasons)
