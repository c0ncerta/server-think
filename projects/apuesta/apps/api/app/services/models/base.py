"""Base classes for the prediction model strategy pattern."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.services.common import MatchProbabilities


@dataclass(slots=True)
class DataQualityInfo:
    """Captures how reliable the input data is for a given match."""
    sample_home: int
    sample_away: int
    has_xg: bool
    shrinkage_applied: bool
    quality_score: float  # 0-1, higher = better
    mapping_confidence: float = 0.5
    source_completeness: float = 0.5
    sample_min: int = 0
    xg_fallback_applied: bool = False
    goal_feature_quality: str = 'UNKNOWN'


def compute_data_quality_score(
    sample_home: int,
    sample_away: int,
    has_xg: bool,
    shrinkage_applied: bool,
    mapping_confidence: float = 0.5,
    source_completeness: float = 0.5,
    min_sample: int = 4,
    good_sample: int = 8,
) -> float:
    """Compute a 0-1 quality score from data availability indicators."""
    min_sample_size = min(sample_home, sample_away)

    # Sample component (0-0.35)
    if min_sample_size >= good_sample:
        sample_score = 0.35
    elif min_sample_size >= min_sample:
        sample_score = 0.18 + 0.17 * (min_sample_size - min_sample) / max(1, good_sample - min_sample)
    elif min_sample_size > 0:
        sample_score = 0.08 * min_sample_size / max(1, min_sample)
    else:
        sample_score = 0.0

    # xG availability (0-0.2)
    xg_score = 0.2 if has_xg else 0.0

    # Shrinkage bonus (0-0.1) — no shrinkage means cleaner signal
    shrinkage_score = 0.0 if shrinkage_applied else 0.1

    mapping_score = 0.2 * min(1.0, max(0.0, mapping_confidence))
    source_score = 0.15 * min(1.0, max(0.0, source_completeness))

    return min(1.0, sample_score + xg_score + shrinkage_score + mapping_score + source_score)


def goal_feature_quality_marker(
    *,
    sample_home: int,
    sample_away: int,
    has_xg: bool,
    shrinkage_applied: bool,
    min_sample: int = 4,
    good_sample: int = 8,
) -> str:
    """Classify goal-market feature reliability into compact operational markers."""
    sample_min = min(sample_home, sample_away)
    if not has_xg:
        return 'LEAGUE_FALLBACK'
    if shrinkage_applied:
        return 'SHRUNK_LOW_SAMPLE' if sample_min < min_sample else 'SHRUNK'
    if sample_min >= good_sample:
        return 'FULL_XG'
    if sample_min >= min_sample:
        return 'PARTIAL_XG'
    return 'LOW_SAMPLE'


class PredictionModel(ABC):
    """Abstract base for prediction models (strategy pattern)."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Unique model identifier."""

    @abstractmethod
    def predict(
        self,
        lambda_home: float,
        lambda_away: float,
        *,
        ou_lines: tuple[float, ...] = (0.5, 1.5, 2.5, 3.5, 4.5),
    ) -> MatchProbabilities:
        """Produce full multi-market probabilities from per-team lambdas."""
