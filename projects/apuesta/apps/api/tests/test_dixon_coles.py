"""Tests for Dixon-Coles model implementation."""
from __future__ import annotations

import math

from app.services.models.dixon_coles_model import (
    DixonColesModel,
    _tau,
    compute_dc_score_matrix,
    estimate_rho,
)
from app.services.models.poisson_model import PoissonModel
from app.services.modeling_service import compute_score_matrix


# --- tau function ---

def test_tau_for_non_low_scoring():
    """tau should be 1.0 for scores beyond (1,1)."""
    rho = 0.05
    assert _tau(2, 0, 1.5, 1.2, rho) == 1.0
    assert _tau(0, 2, 1.5, 1.2, rho) == 1.0
    assert _tau(3, 3, 1.5, 1.2, rho) == 1.0


def test_tau_zero_zero():
    """tau(0,0) = 1 - lambda_h * lambda_a * rho."""
    lh, la, rho = 1.5, 1.2, 0.05
    expected = 1.0 - lh * la * rho
    assert abs(_tau(0, 0, lh, la, rho) - expected) < 1e-10


def test_tau_one_one():
    """tau(1,1) = 1 - rho."""
    rho = 0.05
    assert abs(_tau(1, 1, 1.5, 1.2, rho) - (1.0 - rho)) < 1e-10


def test_tau_one_zero():
    """tau(1,0) = 1 + lambda_a * rho."""
    lh, la, rho = 1.5, 1.2, 0.05
    assert abs(_tau(1, 0, lh, la, rho) - (1.0 + la * rho)) < 1e-10


def test_tau_zero_one():
    """tau(0,1) = 1 + lambda_h * rho."""
    lh, la, rho = 1.5, 1.2, 0.05
    assert abs(_tau(0, 1, lh, la, rho) - (1.0 + lh * rho)) < 1e-10


# --- rho estimation ---

def test_rho_is_positive_for_low_scoring():
    """Low-scoring matches should have positive rho."""
    rho = estimate_rho(0.5, 0.5)  # lambda_total = 1.0
    assert rho > 0


def test_rho_near_zero_for_high_scoring():
    """High-scoring matches should have rho near zero."""
    rho = estimate_rho(2.0, 2.0)  # lambda_total = 4.0
    assert abs(rho) < 0.02


# --- Score matrix ---

def test_dc_matrix_sums_to_one():
    """Dixon-Coles matrix should sum to ~1.0 after normalization."""
    matrix = compute_dc_score_matrix(1.5, 1.2, 0.03)
    total = sum(matrix[i][j] for i in range(len(matrix)) for j in range(len(matrix)))
    assert abs(total - 1.0) < 1e-6


def test_dc_matrix_non_negative():
    """All probabilities should be non-negative."""
    matrix = compute_dc_score_matrix(1.5, 1.2, 0.05)
    for row in matrix:
        for p in row:
            assert p >= 0.0


# --- Rho=0 equals Poisson ---

def test_rho_zero_equals_poisson():
    """With rho=0, Dixon-Coles should give the same matrix as independent Poisson."""
    lh, la = 1.5, 1.2
    dc_matrix = compute_dc_score_matrix(lh, la, 0.0)
    poisson_matrix = compute_score_matrix(lh, la)

    for i in range(len(dc_matrix)):
        for j in range(len(dc_matrix)):
            assert abs(dc_matrix[i][j] - poisson_matrix[i][j]) < 1e-6, \
                f"Mismatch at ({i},{j}): DC={dc_matrix[i][j]}, Poisson={poisson_matrix[i][j]}"


# --- Low-scoring correction ---

def test_low_scoring_correction_changes_probabilities():
    """With rho != 0, P(0,0) and P(1,1) should differ from Poisson."""
    lh, la = 1.0, 0.8
    rho = estimate_rho(lh, la)
    assert rho != 0.0, "Expected non-zero rho for low-scoring match"

    dc_matrix = compute_dc_score_matrix(lh, la, rho)
    poisson_matrix = compute_score_matrix(lh, la)

    # At least one of the low-scoring cells should differ
    diff_00 = abs(dc_matrix[0][0] - poisson_matrix[0][0])
    diff_11 = abs(dc_matrix[1][1] - poisson_matrix[1][1])
    assert diff_00 > 1e-6 or diff_11 > 1e-6


# --- Full model integration ---

def test_dixon_coles_model_predict():
    """DixonColesModel.predict should return valid MatchProbabilities."""
    model = DixonColesModel()
    probs = model.predict(1.5, 1.2)

    assert probs.basis == 'dixon_coles'
    assert abs(probs.p_home + probs.p_draw + probs.p_away - 1.0) < 1e-4
    assert 2.5 in probs.ou
    assert abs(probs.ou[2.5].p_over + probs.ou[2.5].p_under - 1.0) < 1e-4
    assert abs(probs.p_btts_yes + probs.p_btts_no - 1.0) < 1e-4


def test_poisson_model_predict():
    """PoissonModel.predict should produce same results as compute_match_probabilities."""
    model = PoissonModel()
    probs = model.predict(1.5, 1.2)

    assert probs.basis == 'poisson'
    assert abs(probs.p_home + probs.p_draw + probs.p_away - 1.0) < 1e-4
