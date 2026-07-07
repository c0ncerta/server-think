"""Tests for the pricing service."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.core.settings import Settings
from app.services.modeling_service import MatchProbabilities
from app.services.models.base import DataQualityInfo
from app.services.pricing_service import (
    PricingResult,
    BookmakerOddsInfo,
    classify_pricing_input_markets,
    compute_all_pricing_for_match,
    compute_consensus_prob,
    compute_pricing_for_selection,
    _compute_mispricing_score,
    _compute_uncertainty_score,
)


def _make_quality(
    score: float = 0.8,
    *,
    mapping_confidence: float = 0.9,
    source_completeness: float = 0.9,
    sample_home: int = 8,
    sample_away: int = 8,
    has_xg: bool = True,
    shrinkage_applied: bool = False,
    xg_fallback_applied: bool = False,
    goal_feature_quality: str = 'FULL_XG',
) -> DataQualityInfo:
    return DataQualityInfo(
        sample_home=sample_home,
        sample_away=sample_away,
        has_xg=has_xg,
        shrinkage_applied=shrinkage_applied,
        sample_min=min(sample_home, sample_away),
        xg_fallback_applied=xg_fallback_applied,
        goal_feature_quality=goal_feature_quality,
        quality_score=score,
        mapping_confidence=mapping_confidence,
        source_completeness=source_completeness,
    )


def _make_odds_info(
    bookmaker: str,
    odds: float,
    hours_ago: float = 1.0,
    *,
    source: str = 'api',
) -> BookmakerOddsInfo:
    return BookmakerOddsInfo(
        bookmaker=bookmaker,
        odds=odds,
        captured_at=datetime.now(timezone.utc) - timedelta(hours=hours_ago),
        source=source,
    )


def _make_match_probs() -> MatchProbabilities:
    return MatchProbabilities(
        lambda_home=1.4,
        lambda_away=1.1,
        lambda_total=2.5,
        basis='xg',
        p_home=0.46,
        p_draw=0.28,
        p_away=0.26,
        p_btts_yes=0.54,
        p_btts_no=0.46,
    )


# --- Model fair odds ---

def test_model_fair_odds_inverse_prob():
    """model_fair_odds should equal 1 / model_prob."""
    result = compute_pricing_for_selection(
        market_key='OU_2_5', selection='OVER', line=2.5,
        model_prob=0.6, data_quality=_make_quality(),
        odds_infos=[_make_odds_info('stake', 2.0)],
    )
    assert abs(result.model_fair_odds - 1.0 / 0.6) < 1e-3


# --- Consensus ---

def test_consensus_single_book():
    """With a single bookmaker, consensus = that book's implied prob."""
    infos = [_make_odds_info('stake', 2.0)]
    prob, count = compute_consensus_prob(infos)
    assert count == 1
    assert prob is not None
    assert abs(prob - 0.5) < 1e-4  # 1/2.0


def test_consensus_multiple_books():
    """Consensus should average no-vig probs from multiple bookmakers."""
    infos = [
        _make_odds_info('stake', 2.0),    # implied = 0.5
        _make_odds_info('bet365', 2.2),   # implied = 0.4545
    ]
    prob, count = compute_consensus_prob(infos)
    assert count == 2
    assert prob is not None
    expected = (0.5 + 1.0 / 2.2) / 2.0
    assert abs(prob - expected) < 1e-4


# --- Blended weight ---

def test_blended_more_model_with_high_quality():
    """High data quality should give more weight to model."""
    high_q = _make_quality(0.9)
    low_q = _make_quality(0.2)
    odds = [_make_odds_info('stake', 2.0)]

    res_high = compute_pricing_for_selection(
        market_key='OU_2_5', selection='OVER', line=2.5,
        model_prob=0.7, data_quality=high_q, odds_infos=odds,
    )
    res_low = compute_pricing_for_selection(
        market_key='OU_2_5', selection='OVER', line=2.5,
        model_prob=0.7, data_quality=low_q, odds_infos=odds,
    )
    # High quality → blended closer to model (0.7)
    # Low quality → blended closer to consensus (0.5)
    assert res_high.blended_prob > res_low.blended_prob


# --- Mispricing score ---

def test_mispricing_score_range():
    """Mispricing score should always be 0-1."""
    assert _compute_mispricing_score(2.0, 1.8) >= 0
    assert _compute_mispricing_score(2.0, 1.8) <= 1
    assert _compute_mispricing_score(5.0, 1.5) <= 1
    assert _compute_mispricing_score(1.5, 2.0) == 0.0  # best < consensus → no mispricing


# --- Stale flag ---

def test_stale_flag_when_old():
    """Odds older than 4h should be flagged as stale."""
    old_odds = [_make_odds_info('stake', 2.0, hours_ago=5.0)]
    result = compute_pricing_for_selection(
        market_key='OU_2_5', selection='OVER', line=2.5,
        model_prob=0.6, data_quality=_make_quality(),
        odds_infos=old_odds, stale_hours=4.0,
    )
    assert result.stale_odds_flag is True


def test_no_stale_flag_when_fresh():
    """Recent odds should not be flagged as stale."""
    fresh_odds = [_make_odds_info('stake', 2.0, hours_ago=1.0)]
    result = compute_pricing_for_selection(
        market_key='OU_2_5', selection='OVER', line=2.5,
        model_prob=0.6, data_quality=_make_quality(),
        odds_infos=fresh_odds, stale_hours=4.0,
    )
    assert result.stale_odds_flag is False


# --- Rationale ---

def test_rationale_populated():
    """Rationale should never be empty."""
    result = compute_pricing_for_selection(
        market_key='OU_2_5', selection='OVER', line=2.5,
        model_prob=0.6, data_quality=_make_quality(),
        odds_infos=[_make_odds_info('stake', 2.0)],
    )
    assert len(result.rationale) > 0


# --- Uncertainty score ---

def test_uncertainty_score_range():
    """Uncertainty score should be 0-1."""
    score = _compute_uncertainty_score(0.8, 0.6, 0.55, 3)
    assert 0 <= score <= 1


def test_uncertainty_higher_without_consensus():
    """No consensus data should increase uncertainty."""
    with_consensus = _compute_uncertainty_score(0.8, 0.6, 0.55, 3)
    without_consensus = _compute_uncertainty_score(0.8, 0.6, None, 0)
    assert without_consensus > with_consensus


def test_pricing_contains_mapping_and_source_completeness():
    result = compute_pricing_for_selection(
        market_key='OU_2_5',
        selection='OVER',
        line=2.5,
        model_prob=0.6,
        data_quality=_make_quality(mapping_confidence=0.45, source_completeness=0.55),
        odds_infos=[_make_odds_info('stake', 2.0)],
    )
    assert abs(result.mapping_confidence - 0.45) < 1e-6
    assert abs(result.source_completeness - 0.55) < 1e-6


def test_pricing_contains_goal_feature_quality_markers():
    result = compute_pricing_for_selection(
        market_key='OU_2_5',
        selection='OVER',
        line=2.5,
        model_prob=0.6,
        data_quality=_make_quality(
            sample_home=3,
            sample_away=5,
            has_xg=True,
            shrinkage_applied=True,
            xg_fallback_applied=False,
            goal_feature_quality='SHRUNK_LOW_SAMPLE',
        ),
        odds_infos=[_make_odds_info('stake', 2.0)],
    )
    assert result.sample_home == 3
    assert result.sample_away == 5
    assert result.sample_min == 3
    assert result.has_xg is True
    assert result.shrinkage_applied is True
    assert result.xg_fallback_applied is False
    assert result.goal_feature_quality == 'SHRUNK_LOW_SAMPLE'


# --- Manual priority ---

def test_manual_odds_prioritized_over_api_best_price():
    """If manual odds exist, best_bookmaker should be manual source even if API has higher odds."""
    result = compute_pricing_for_selection(
        market_key='OU_2_5',
        selection='OVER',
        line=2.5,
        model_prob=0.60,
        data_quality=_make_quality(),
        odds_infos=[
            _make_odds_info('stake', 2.25, source='api'),
            _make_odds_info('winamax_es', 2.05, source='manual'),
        ],
        counter_odds_infos=[
            _make_odds_info('stake', 1.70, source='api'),
            _make_odds_info('winamax_es', 1.78, source='manual'),
        ],
    )
    assert result.best_bookmaker == 'winamax_es'
    assert result.best_available_odds is not None
    assert abs(result.best_available_odds - 2.05) < 1e-4
    assert result.odds_source_mix == 'mixed'
    assert result.manual_bookmakers == 1
    assert result.api_bookmakers == 1
    assert result.market_reference_method == 'two_way_no_vig'
    assert result.consensus_method == 'two_way_no_vig'
    assert any('Manual odds prioritized' in reason for reason in result.rationale)


# --- 1X2 multi-way repricing ---

def test_match_result_uses_three_way_no_vig_for_market_and_consensus():
    probs = _make_match_probs()
    all_odds = {
        ('MATCH_RESULT', 'HOME'): [
            _make_odds_info('stake', 2.40),
            _make_odds_info('bet365', 2.30),
        ],
        ('MATCH_RESULT', 'DRAW'): [
            _make_odds_info('stake', 3.40),
            _make_odds_info('bet365', 3.30),
        ],
        ('MATCH_RESULT', 'AWAY'): [
            _make_odds_info('stake', 3.00),
            _make_odds_info('bet365', 3.20),
        ],
    }

    results = compute_all_pricing_for_match(
        probs=probs,
        data_quality=_make_quality(),
        all_bookmaker_odds=all_odds,
    )
    home = next(r for r in results if r.market_key == 'MATCH_RESULT' and r.selection == 'HOME')

    # stake no-vig HOME from (2.40, 3.40, 3.00) ~= 0.399
    assert home.market_prob_no_vig is not None
    assert abs(home.market_prob_no_vig - 0.399) < 0.01

    # consensus avg(no-vig HOME stake, no-vig HOME bet365) ~= 0.407
    assert home.consensus_prob is not None
    assert abs(home.consensus_prob - 0.407) < 0.01
    assert home.market_reference_method == 'three_way_no_vig'
    assert home.consensus_method == 'three_way_no_vig'
    assert home.incomplete_market_bookmakers == 0
    assert home.odds_source_mix == 'api_only'


def test_match_result_three_way_fallback_to_implied_when_incomplete_book():
    probs = _make_match_probs()
    all_odds = {
        ('MATCH_RESULT', 'HOME'): [
            _make_odds_info('stake', 2.40),
            _make_odds_info('bet365', 2.50),
        ],
        ('MATCH_RESULT', 'DRAW'): [
            _make_odds_info('stake', 3.40),
        ],
        ('MATCH_RESULT', 'AWAY'): [
            _make_odds_info('stake', 3.00),
            _make_odds_info('bet365', 3.20),
        ],
    }

    results = compute_all_pricing_for_match(
        probs=probs,
        data_quality=_make_quality(),
        all_bookmaker_odds=all_odds,
    )
    home = next(r for r in results if r.market_key == 'MATCH_RESULT' and r.selection == 'HOME')

    # bet365 has best HOME odds but no DRAW -> fallback to implied for market reference
    assert home.best_bookmaker == 'bet365'
    assert home.market_prob_no_vig is not None
    assert abs(home.market_prob_no_vig - (1.0 / 2.50)) < 1e-4
    assert home.consensus_prob is not None
    assert home.market_reference_method == 'implied'
    assert home.consensus_method == 'three_way_no_vig_with_implied_fallback'
    assert home.incomplete_market_bookmakers == 1


def test_classify_pricing_input_markets_marks_disabled_experimental_market():
    settings = Settings(
        EXPERIMENTAL_MARKETS_ENABLED=False,
        EXPERIMENTAL_MARKETS='CORNERS_OU_9_5',
    )
    diagnostics = classify_pricing_input_markets(
        {
            ('OU_2_5', 'OVER'): [_make_odds_info('stake', 2.0)],
            ('CORNERS_OU_9_5', 'OVER'): [_make_odds_info('stake', 1.9)],
        },
        settings=settings,
    )
    assert diagnostics['disabled_markets'] == ['CORNERS_OU_9_5']
    assert diagnostics['unknown_markets'] == []


def test_classify_pricing_input_markets_applies_readiness_policy_for_experimental() -> None:
    settings = Settings(
        EXPERIMENTAL_MARKETS_ENABLED=True,
        EXPERIMENTAL_MARKETS='CORNERS_OU_9_5',
    )
    diagnostics_without_evidence = classify_pricing_input_markets(
        {
            ('CORNERS_OU_9_5', 'OVER'): [_make_odds_info('stake', 1.9)],
        },
        settings=settings,
    )
    assert diagnostics_without_evidence['disabled_markets'] == []

    diagnostics_with_evidence = classify_pricing_input_markets(
        {
            ('CORNERS_OU_9_5', 'OVER'): [_make_odds_info('stake', 1.9)],
        },
        settings=settings,
        readiness_evidence={
            'CORNERS_OU_9_5': {
                'ingest_runs_with_market_snapshots': 1,
                'pricing_runs_with_market': 1,
                'settlement_runs_with_market': 1,
            }
        },
    )
    assert diagnostics_with_evidence['disabled_markets'] == []
    assert diagnostics_with_evidence['unknown_markets'] == []


def test_classify_pricing_input_markets_marks_unknown_market():
    diagnostics = classify_pricing_input_markets(
        {
            ('OU_2_5', 'OVER'): [_make_odds_info('stake', 2.0)],
            ('TOTALLY_UNKNOWN', 'OVER'): [_make_odds_info('stake', 2.0)],
        },
        settings=Settings(),
    )
    assert diagnostics['disabled_markets'] == []
    assert diagnostics['unknown_markets'] == ['TOTALLY_UNKNOWN']
