"""Independent bivariate Poisson model — wraps the existing baseline."""
from __future__ import annotations

from app.services.common import MatchProbabilities
from app.services.modeling_service import compute_match_probabilities
from app.services.models.base import PredictionModel


class PoissonModel(PredictionModel):
    """Baseline independent bivariate Poisson model (existing behavior)."""

    @property
    def name(self) -> str:
        return 'poisson'

    def predict(
        self,
        lambda_home: float,
        lambda_away: float,
        *,
        ou_lines: tuple[float, ...] = (0.5, 1.5, 2.5, 3.5, 4.5),
    ) -> MatchProbabilities:
        return compute_match_probabilities(lambda_home, lambda_away, self.name, ou_lines)
