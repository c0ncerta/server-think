"""Tests for the composite filter service."""
from __future__ import annotations

from app.services.filter_service import evaluate_filter, _compute_composite_score
from app.services.pricing_service import PricingResult


def _make_pricing(**overrides) -> PricingResult:
    """Create a PricingResult with sensible defaults, overrideable."""
    defaults = dict(
        market_key='OU_2_5', selection='OVER', line=2.5,
        model_prob=0.6, model_fair_odds=1.6667,
        market_prob_no_vig=0.5, market_fair_odds=2.0,
        best_available_odds=2.2, best_bookmaker='stake',
        consensus_prob=0.52, consensus_fair_odds=1.923,
        num_bookmakers=3,
        blended_prob=0.58, blended_fair_odds=1.724,
        raw_edge=0.145, blended_edge=0.125,
        ev_model=0.32, ev_blended=0.276,
        mispricing_score=0.4, uncertainty_score=0.3,
        stale_odds_flag=False, data_quality_score=0.8,
        market_reference_method='two_way_no_vig',
        consensus_method='two_way_no_vig',
        incomplete_market_bookmakers=0,
        rationale=['Model sees value'],
    )
    defaults.update(overrides)
    return PricingResult(**defaults)


# --- Hard reject gates ---

def test_rejects_negative_ev():
    """EV <= 0 should be rejected."""
    pricing = _make_pricing(ev_blended=-0.05, blended_edge=-0.02)
    result = evaluate_filter(pricing)
    assert result.passes is False
    assert any('EV' in r for r in result.skip_reasons)


def test_rejects_low_edge():
    """Blended edge < 2% should be rejected."""
    pricing = _make_pricing(blended_edge=0.015)
    result = evaluate_filter(pricing)
    assert result.passes is False
    assert any('edge' in r.lower() for r in result.skip_reasons)


def test_rejects_low_data_quality():
    """Data quality < 0.2 should be rejected."""
    pricing = _make_pricing(data_quality_score=0.1)
    result = evaluate_filter(pricing)
    assert result.passes is False
    assert any('quality' in r.lower() for r in result.skip_reasons)


def test_rejects_low_mapping_confidence():
    """Low mapping confidence should be rejected."""
    pricing = _make_pricing(mapping_confidence=0.2)
    result = evaluate_filter(pricing, min_mapping_confidence=0.3)
    assert result.passes is False
    assert any('mapping' in r.lower() for r in result.skip_reasons)


def test_rejects_low_source_completeness():
    """Low source completeness should be rejected."""
    pricing = _make_pricing(source_completeness=0.2)
    result = evaluate_filter(pricing, min_source_completeness=0.3)
    assert result.passes is False
    assert any('source completeness' in r.lower() for r in result.skip_reasons)


def test_rejects_stale_single_book():
    """Stale odds with single bookmaker should be rejected."""
    pricing = _make_pricing(stale_odds_flag=True, num_bookmakers=1)
    result = evaluate_filter(pricing, reject_stale_single_book=True)
    assert result.passes is False
    assert any('stale' in r.lower() for r in result.skip_reasons)


def test_stale_single_book_can_pass_with_risk_flag():
    """By default stale+single-book is not a hard reject."""
    pricing = _make_pricing(stale_odds_flag=True, num_bookmakers=1)
    result = evaluate_filter(pricing)
    assert result.passes is True
    assert any('stale odds' in f.lower() for f in result.risk_flags)


def test_stale_with_multi_book_passes():
    """Stale odds with multiple bookmakers should pass (just flagged)."""
    pricing = _make_pricing(stale_odds_flag=True, num_bookmakers=3)
    result = evaluate_filter(pricing)
    assert result.passes is True
    assert any('stale' in f.lower() for f in result.risk_flags)


def test_rejects_divergent_model_market():
    """Opposite model/consensus divergence > 15pp should be rejected."""
    # Model says 70% (favors bet), consensus says 40% (doesn't favor bet)
    # best_odds = 2.2 → implied = 45%
    # model_prob 0.7 > implied → model favors
    # consensus_prob 0.4 < implied → consensus doesn't favor
    pricing = _make_pricing(
        model_prob=0.70,
        consensus_prob=0.40,
        best_available_odds=2.2,
    )
    result = evaluate_filter(pricing, max_model_market_divergence=0.15)
    assert result.passes is False
    assert any('diverge' in r.lower() for r in result.skip_reasons)


# --- Passing filter ---

def test_good_opportunity_passes():
    """A solid opportunity should pass all gates."""
    pricing = _make_pricing()
    result = evaluate_filter(pricing)
    assert result.passes is True
    assert result.composite_score > 0


def test_rejects_no_odds():
    """No odds available should be rejected."""
    pricing = _make_pricing(best_available_odds=None)
    result = evaluate_filter(pricing)
    assert result.passes is False


# --- Composite score ---

def test_composite_score_monotonic():
    """Better inputs should give higher composite score."""
    # Good opportunity
    good = _make_pricing(blended_edge=0.10, ev_blended=0.20, mispricing_score=0.6)
    # Mediocre opportunity
    mediocre = _make_pricing(blended_edge=0.03, ev_blended=0.04, mispricing_score=0.1)

    score_good = _compute_composite_score(good)
    score_mediocre = _compute_composite_score(mediocre)
    assert score_good > score_mediocre


def test_skip_reasons_populated_for_rejected():
    """Rejected bets should include reason strings."""
    pricing = _make_pricing(ev_blended=-0.1, blended_edge=-0.05, data_quality_score=0.1)
    result = evaluate_filter(pricing)
    assert result.passes is False
    assert len(result.skip_reasons) > 0


def test_match_result_fallback_penalizes_composite_score():
    strong = _make_pricing(
        market_key='MATCH_RESULT',
        selection='HOME',
        market_reference_method='three_way_no_vig',
        consensus_method='three_way_no_vig',
        incomplete_market_bookmakers=0,
    )
    weak = _make_pricing(
        market_key='MATCH_RESULT',
        selection='HOME',
        market_reference_method='implied',
        consensus_method='three_way_no_vig_with_implied_fallback',
        incomplete_market_bookmakers=2,
    )

    strong_result = evaluate_filter(strong)
    weak_result = evaluate_filter(weak)

    assert strong_result.passes is True
    assert weak_result.passes is True
    assert weak_result.composite_score < strong_result.composite_score
    assert strong_result.structure_penalty == 0.0
    assert weak_result.structure_penalty > 0.0
    assert any('structure penalty' in f.lower() for f in weak_result.risk_flags)


def test_match_result_rejects_marginal_edge_when_structure_is_weak():
    pricing = _make_pricing(
        market_key='MATCH_RESULT',
        selection='HOME',
        blended_edge=0.03,
        consensus_method='implied',
        market_reference_method='implied',
        incomplete_market_bookmakers=3,
    )

    result = evaluate_filter(pricing)
    assert result.passes is False
    assert any('coverage too weak' in reason.lower() for reason in result.skip_reasons)
