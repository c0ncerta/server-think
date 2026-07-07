"""Dixon-Coles model — adjusts low-scoring outcomes for better OU 2.5 accuracy.

References:
  Dixon, M.J. & Coles, S.G. (1997). Modelling Association Football Scores
  and Inefficiencies in the Football Betting Market.
  Journal of the Royal Statistical Society, Series C (Applied Statistics),
  46(2), 265-280.
"""
from __future__ import annotations

import math
from dataclasses import field

from app.services.common import MatchProbabilities, OUProbs, poisson_pmf as _poisson_pmf
from app.services.modeling_service import MAX_GOALS
from app.services.models.base import PredictionModel


def _tau(i: int, j: int, lambda_home: float, lambda_away: float, rho: float) -> float:
    """Dixon-Coles tau correction factor for score (i, j).

    Only modifies P(0,0), P(1,0), P(0,1), P(1,1).
    For all other scores, tau = 1.0 (no correction).
    """
    if i == 0 and j == 0:
        return 1.0 - lambda_home * lambda_away * rho
    elif i == 1 and j == 0:
        return 1.0 + lambda_away * rho
    elif i == 0 and j == 1:
        return 1.0 + lambda_home * rho
    elif i == 1 and j == 1:
        return 1.0 - rho
    return 1.0


def compute_dc_score_matrix(
    lambda_home: float,
    lambda_away: float,
    rho: float,
) -> list[list[float]]:
    """Compute Dixon-Coles adjusted score matrix.

    matrix[i][j] = tau(i,j) * Poisson(i; lambda_home) * Poisson(j; lambda_away)
    """
    n = MAX_GOALS + 1
    matrix = []
    for i in range(n):
        row = []
        for j in range(n):
            p_ij = _poisson_pmf(i, lambda_home) * _poisson_pmf(j, lambda_away)
            tau = _tau(i, j, lambda_home, lambda_away, rho)
            # Ensure non-negative probabilities
            row.append(max(0.0, p_ij * tau))
        matrix.append(row)

    # Renormalize so matrix sums to 1.0
    total = sum(matrix[i][j] for i in range(n) for j in range(n))
    if total > 0 and abs(total - 1.0) > 1e-9:
        for i in range(n):
            for j in range(n):
                matrix[i][j] /= total

    return matrix


def estimate_rho(
    lambda_home: float,
    lambda_away: float,
    *,
    low_scoring_bias: float = 0.03,
) -> float:
    """Estimate rho parameter for Dixon-Coles model.

    A positive rho means 0-0 draws are less likely than independent Poisson
    predicts, and 1-1 draws are more likely. Typical range: [-0.1, 0.1].

    In production, rho should be estimated via MLE on historical data.
    This simplified version uses a heuristic based on lambda values:
    - When lambda_total is low (< 2.0), low-scoring matches are slightly
      more correlated → rho shifts positive
    - When lambda_total is high (> 3.0), less correlation → rho ~0

    The `low_scoring_bias` parameter controls the default correction strength.
    """
    lambda_total = lambda_home + lambda_away

    # Constrain rho so tau values stay non-negative
    max_rho_positive = min(
        1.0 / (lambda_home * lambda_away) if lambda_home * lambda_away > 0 else 1.0,
        1.0,
    )
    max_rho_negative = min(
        1.0 / max(lambda_home, lambda_away) if max(lambda_home, lambda_away) > 0 else 1.0,
        1.0,
    )

    # Heuristic: rho is larger when lambda_total is small
    if lambda_total < 1.5:
        rho = low_scoring_bias * 1.5
    elif lambda_total < 2.5:
        rho = low_scoring_bias * (2.5 - lambda_total)
    elif lambda_total < 3.5:
        rho = -low_scoring_bias * (lambda_total - 2.5) * 0.3
    else:
        rho = -low_scoring_bias * 0.3

    # Clamp to valid range
    rho = max(-max_rho_negative, min(max_rho_positive, rho))
    return rho


class DixonColesModel(PredictionModel):
    """Dixon-Coles model with tau correction for low-scoring outcomes."""

    def __init__(self, low_scoring_bias: float = 0.03) -> None:
        self._low_scoring_bias = low_scoring_bias

    @property
    def name(self) -> str:
        return 'dixon_coles'

    def predict(
        self,
        lambda_home: float,
        lambda_away: float,
        *,
        ou_lines: tuple[float, ...] = (0.5, 1.5, 2.5, 3.5, 4.5),
    ) -> MatchProbabilities:
        rho = estimate_rho(lambda_home, lambda_away, low_scoring_bias=self._low_scoring_bias)
        matrix = compute_dc_score_matrix(lambda_home, lambda_away, rho)
        n = len(matrix)

        # 1X2
        p_home = sum(matrix[i][j] for i in range(n) for j in range(n) if i > j)
        p_draw = sum(matrix[i][i] for i in range(n))
        p_away = max(0.0, 1.0 - p_home - p_draw)

        # BTTS
        p_btts_yes = sum(matrix[i][j] for i in range(1, n) for j in range(1, n))

        # Double Chance
        p_home_draw = p_home + p_draw
        p_draw_away = p_draw + p_away
        p_home_away = p_home + p_away

        # Win to Nil
        p_home_win_to_nil = sum(matrix[i][0] for i in range(1, n))
        p_away_win_to_nil = sum(matrix[0][j] for j in range(1, n))

        # Over/Under for each line
        ou: dict[float, OUProbs] = {}
        for line in ou_lines:
            p_over = sum(matrix[i][j] for i in range(n) for j in range(n) if (i + j) > line)
            ou[line] = OUProbs(line=line, p_over=p_over, p_under=1.0 - p_over)

        return MatchProbabilities(
            lambda_home=lambda_home,
            lambda_away=lambda_away,
            lambda_total=lambda_home + lambda_away,
            basis=self.name,
            p_home=p_home,
            p_draw=p_draw,
            p_away=p_away,
            p_btts_yes=p_btts_yes,
            p_btts_no=1.0 - p_btts_yes,
            p_home_draw=p_home_draw,
            p_draw_away=p_draw_away,
            p_home_away=p_home_away,
            p_home_win_to_nil=p_home_win_to_nil,
            p_away_win_to_nil=p_away_win_to_nil,
            ou=ou,
            score_matrix=matrix,
        )
