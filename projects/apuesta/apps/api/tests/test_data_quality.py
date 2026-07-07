from __future__ import annotations

from app.services.models.base import compute_data_quality_score, goal_feature_quality_marker


def test_data_quality_score_improves_with_mapping_confidence() -> None:
    low = compute_data_quality_score(
        sample_home=6,
        sample_away=6,
        has_xg=True,
        shrinkage_applied=False,
        mapping_confidence=0.2,
        source_completeness=0.8,
    )
    high = compute_data_quality_score(
        sample_home=6,
        sample_away=6,
        has_xg=True,
        shrinkage_applied=False,
        mapping_confidence=0.9,
        source_completeness=0.8,
    )
    assert high > low


def test_data_quality_score_improves_with_source_completeness() -> None:
    low = compute_data_quality_score(
        sample_home=6,
        sample_away=6,
        has_xg=True,
        shrinkage_applied=False,
        mapping_confidence=0.8,
        source_completeness=0.2,
    )
    high = compute_data_quality_score(
        sample_home=6,
        sample_away=6,
        has_xg=True,
        shrinkage_applied=False,
        mapping_confidence=0.8,
        source_completeness=0.9,
    )
    assert high > low


def test_goal_feature_quality_marker_with_full_xg() -> None:
    marker = goal_feature_quality_marker(
        sample_home=8,
        sample_away=9,
        has_xg=True,
        shrinkage_applied=False,
        min_sample=4,
        good_sample=8,
    )
    assert marker == 'FULL_XG'


def test_goal_feature_quality_marker_with_fallback() -> None:
    marker = goal_feature_quality_marker(
        sample_home=0,
        sample_away=0,
        has_xg=False,
        shrinkage_applied=False,
    )
    assert marker == 'LEAGUE_FALLBACK'
