import math

from app.services.modeling_service import (
    TeamForm,
    _ema,
    compute_lambda_total,
    poisson_over25_prob,
)
from app.services.common import (
    choose_side,
    compute_ev,
    confidence_label,
    fractional_kelly,
    no_vig_from_two_sides,
)


# --- Poisson / modeling ---

def test_poisson_formula() -> None:
    lam = 2.7
    expected = 1 - math.exp(-lam) * (1 + lam + (lam**2) / 2)
    assert poisson_over25_prob(lam) == expected


def test_poisson_zero_lambda() -> None:
    assert poisson_over25_prob(0.0) == 0.0


def test_poisson_high_lambda() -> None:
    result = poisson_over25_prob(5.0)
    assert 0.85 < result < 1.0


def test_compute_lambda_total_symmetry() -> None:
    form = TeamForm(xgf_roll=1.5, xga_roll=1.5, sample_size=8)
    lam = compute_lambda_total(form, form, home_adv=1.0)
    assert abs(lam - 3.0) < 1e-9


def test_compute_lambda_total_home_advantage() -> None:
    home = TeamForm(xgf_roll=1.5, xga_roll=1.0, sample_size=8)
    away = TeamForm(xgf_roll=1.0, xga_roll=1.5, sample_size=8)
    lam_with_adv = compute_lambda_total(home, away, home_adv=1.1)
    lam_no_adv = compute_lambda_total(home, away, home_adv=1.0)
    assert lam_with_adv != lam_no_adv


def test_ema_single_value() -> None:
    assert _ema([2.0], 8) == 2.0


def test_ema_trend() -> None:
    values = [1.0, 1.0, 1.0, 3.0, 3.0, 3.0]
    result = _ema(values, 4)
    # EMA should be closer to 3.0 than SMA
    sma = sum(values) / len(values)
    assert result > sma


# --- Common service ---

def test_no_vig_probabilities_sum_to_one() -> None:
    p_over, p_under = no_vig_from_two_sides(1.91, 1.91)
    assert round(p_over + p_under, 6) == 1.0


def test_no_vig_asymmetric() -> None:
    p_over, p_under = no_vig_from_two_sides(2.40, 1.60)
    assert p_over < p_under
    assert round(p_over + p_under, 6) == 1.0


def test_compute_ev() -> None:
    assert round(compute_ev(0.55, 2.1), 4) == 0.155


def test_compute_ev_bad_odds() -> None:
    assert compute_ev(0.55, 1.0) == -1.0
    assert compute_ev(0.55, 0.5) == -1.0


def test_fractional_kelly_with_cap() -> None:
    assert fractional_kelly(0.30, 1.8) == 0.0
    assert fractional_kelly(0.70, 2.4, frac=0.25, cap=0.02) == 0.02


def test_fractional_kelly_bad_odds() -> None:
    assert fractional_kelly(0.70, 1.0) == 0.0
    assert fractional_kelly(0.70, 0.5) == 0.0


def test_choose_side_thresholds() -> None:
    assert choose_side(ev_over=0.05, ev_under=-0.01, edge_over=0.04, edge_under=-0.01) == 'OVER'
    assert choose_side(ev_over=0.01, ev_under=0.06, edge_over=0.02, edge_under=0.04) == 'UNDER'
    assert choose_side(ev_over=0.02, ev_under=0.01, edge_over=0.02, edge_under=0.01) == 'NO_BET'


def test_choose_side_both_ok() -> None:
    assert choose_side(ev_over=0.10, ev_under=0.05, edge_over=0.05, edge_under=0.04) == 'OVER'
    assert choose_side(ev_over=0.05, ev_under=0.10, edge_over=0.04, edge_under=0.05) == 'UNDER'


def test_choose_side_custom_min_edge() -> None:
    assert choose_side(
        ev_over=0.03,
        ev_under=0.02,
        edge_over=0.025,
        edge_under=0.02,
        min_edge=0.02,
    ) == 'OVER'
    assert choose_side(
        ev_over=0.03,
        ev_under=0.02,
        edge_over=0.025,
        edge_under=0.02,
        min_edge=0.03,
    ) == 'NO_BET'


def test_confidence_label_default_thresholds() -> None:
    assert confidence_label(0.035, 0.60) == 'HIGH'
    assert confidence_label(0.10, 0.44) == 'MEDIUM'
    assert confidence_label(0.05, 0.52) == 'MEDIUM'
    assert confidence_label(0.02, 0.50) == 'LOW'


def test_confidence_label_custom_thresholds() -> None:
    assert confidence_label(
        0.07,
        0.62,
        high_edge=0.07,
        high_prob=0.62,
        medium_edge=0.04,
        medium_prob=0.52,
    ) == 'HIGH'
    assert confidence_label(
        0.045,
        0.53,
        high_edge=0.07,
        high_prob=0.62,
        medium_edge=0.04,
        medium_prob=0.52,
    ) == 'MEDIUM'


def test_confidence_label_longshot_without_large_edge_stays_low() -> None:
    assert confidence_label(0.09, 0.44) == 'LOW'
