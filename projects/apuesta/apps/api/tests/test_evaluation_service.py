"""Tests for evaluation helpers used in historical reporting."""
from __future__ import annotations

from datetime import datetime, timezone

from app.models import EvaluationReport
from app.services.evaluation_service import (
    EvaluationPick,
    build_report_snapshot,
    clv_proxy_pct,
    compare_calibration_summaries,
    compare_grouped_calibration_summaries,
    get_evaluation_report_detail,
    penalty_tier,
    run_experimental_settlement_dry_run,
    settle_selection,
    settle_selection_decision,
    find_report_snapshot_by_signature,
    list_evaluation_report_summaries,
    purge_evaluation_reports,
    summarize_calibration,
    summarize_grouped_calibration,
    summarize_grouped,
    summarize_picks,
)


class _DummyScalarResult:
    def __init__(self, rows: list[EvaluationReport]) -> None:
        self._rows = rows

    def all(self) -> list[EvaluationReport]:
        return self._rows


class _DummyEvalDB:
    def __init__(self, rows: list[EvaluationReport]) -> None:
        self._rows = rows

    def scalars(self, _stmt: object) -> _DummyScalarResult:
        return _DummyScalarResult(self._rows)


class _DummyEvalDetailDB:
    def __init__(self, row: EvaluationReport | None) -> None:
        self._row = row

    def get(self, *_args, **_kwargs) -> EvaluationReport | None:
        return self._row


class _DummyCountSession:
    def __init__(self, count: int, rowcount: int = 0):
        self._count = count
        self._rowcount = rowcount
        self.execute_calls = 0

    def scalar(self, *args, **kwargs):  # noqa: ANN002, ANN003
        return self._count

    def execute(self, *args, **kwargs):  # noqa: ANN002, ANN003
        self.execute_calls += 1

        class _Result:
            def __init__(self, rowcount: int):
                self.rowcount = rowcount

        return _Result(self._rowcount)


def test_penalty_tier_boundaries():
    assert penalty_tier(0.0) == 'NONE'
    assert penalty_tier(0.03) == 'LOW'
    assert penalty_tier(0.10) == 'MEDIUM'
    assert penalty_tier(0.20) == 'HIGH'
    assert penalty_tier(-1.0) == 'NONE'
    assert penalty_tier(2.0) == 'HIGH'


def test_penalty_tier_custom_thresholds():
    assert penalty_tier(0.04, low_max=0.04, medium_max=0.10) == 'LOW'
    assert penalty_tier(0.08, low_max=0.04, medium_max=0.10) == 'MEDIUM'
    assert penalty_tier(0.14, low_max=0.04, medium_max=0.10) == 'HIGH'


def test_settle_selection_supported_markets():
    # OU
    assert settle_selection(market_key='OU_2_5', selection='OVER', line=2.5, home_goals=2, away_goals=1) is True
    assert settle_selection(market_key='OU_2_5', selection='UNDER', line=2.5, home_goals=2, away_goals=1) is False
    # 1X2
    assert settle_selection(market_key='MATCH_RESULT', selection='HOME', line=None, home_goals=2, away_goals=1) is True
    assert settle_selection(market_key='MATCH_RESULT', selection='DRAW', line=None, home_goals=1, away_goals=1) is True
    assert settle_selection(market_key='MATCH_RESULT', selection='AWAY', line=None, home_goals=0, away_goals=2) is True
    # BTTS
    assert settle_selection(market_key='BTTS', selection='YES', line=None, home_goals=1, away_goals=1) is True
    assert settle_selection(market_key='BTTS', selection='NO', line=None, home_goals=1, away_goals=1) is False


def test_settle_selection_decision_marks_experimental_market_as_stub():
    decision = settle_selection_decision(
        market_key='CORNERS_OU_9_5',
        selection='OVER',
        line=9.5,
        home_goals=2,
        away_goals=1,
    )
    assert decision.won is None
    assert decision.settled is False
    assert decision.skip_reason == 'experimental_market_settlement_not_implemented'
    assert settle_selection(
        market_key='CORNERS_OU_9_5',
        selection='OVER',
        line=9.5,
        home_goals=2,
        away_goals=1,
    ) is None


def test_settle_selection_decision_returns_reason_for_unsupported_or_invalid_market_data():
    unknown_market = settle_selection_decision(
        market_key='UNKNOWN_MARKET',
        selection='OVER',
        line=None,
        home_goals=2,
        away_goals=1,
    )
    assert unknown_market.won is None
    assert unknown_market.settled is False
    assert unknown_market.skip_reason == 'unsupported_market_for_settlement'

    invalid_match_result_selection = settle_selection_decision(
        market_key='MATCH_RESULT',
        selection='OVER',
        line=None,
        home_goals=2,
        away_goals=1,
    )
    assert invalid_match_result_selection.won is None
    assert invalid_match_result_selection.settled is False
    assert invalid_match_result_selection.skip_reason == 'unsupported_match_result_selection'


def test_run_experimental_settlement_dry_run_counts_stub_skip_reasons():
    result = run_experimental_settlement_dry_run(
        market_keys=['CORNERS_OU_9_5', 'CARDS_OU_4_5'],
        home_goals=2,
        away_goals=1,
    )
    assert result['markets'] == ['CARDS_OU_4_5', 'CORNERS_OU_9_5']
    assert result['candidates'] == 2
    assert result['settled'] == 0
    assert result['skip_reasons'] == {'experimental_market_settlement_not_implemented': 2}


def test_run_experimental_settlement_dry_run_tracks_unknown_market_reason():
    result = run_experimental_settlement_dry_run(
        market_keys=['UNKNOWN_MARKET'],
        home_goals=2,
        away_goals=1,
    )
    assert result['markets'] == ['UNKNOWN_MARKET']
    assert result['candidates'] == 1
    assert result['settled'] == 0
    assert result['skip_reasons'] == {'unsupported_market_for_settlement': 1}


def test_summarize_helpers():
    picks = [
        EvaluationPick(
            market='MATCH_RESULT',
            structure_penalty=0.20,
            structure_tier='HIGH',
            won=True,
            stake_units=10.0,
            profit_units=12.0,
            ev_blended=0.08,
            composite_score=0.70,
            clv_proxy_pct=5.0,
        ),
        EvaluationPick(
            market='OU_2_5',
            structure_penalty=0.00,
            structure_tier='NONE',
            won=False,
            stake_units=10.0,
            profit_units=-10.0,
            ev_blended=0.03,
            composite_score=0.60,
            clv_proxy_pct=None,
        ),
    ]

    overall = summarize_picks(picks)
    assert overall['picks'] == 2
    assert overall['wins'] == 1
    assert abs(float(overall['hit_rate']) - 0.5) < 1e-6
    assert abs(float(overall['roi_pct']) - 10.0) < 1e-6
    assert overall['clv_samples'] == 1
    assert abs(float(overall['avg_clv_proxy_pct']) - 5.0) < 1e-6

    grouped = summarize_grouped(picks, key_fn=lambda p: p.structure_tier)
    assert grouped['HIGH']['picks'] == 1
    assert grouped['NONE']['picks'] == 1


def test_clv_proxy_pct_behavior():
    assert clv_proxy_pct(2.0, 1.8) is not None
    assert abs(clv_proxy_pct(2.0, 1.8) - 11.1111) < 1e-4
    assert clv_proxy_pct(1.9, 2.0) is not None
    assert clv_proxy_pct(None, 2.0) is None
    assert clv_proxy_pct(2.0, None) is None


def test_purge_evaluation_reports_dry_run_does_not_delete() -> None:
    db = _DummyCountSession(count=7, rowcount=7)
    result = purge_evaluation_reports(
        db,  # type: ignore[arg-type]
        retention_days=90,
        report_type='structure_penalty_eval',
        dry_run=True,
        now_utc=datetime(2026, 3, 16, 9, 0, tzinfo=timezone.utc),
    )
    assert result.retention_days == 90
    assert result.report_type == 'structure_penalty_eval'
    assert result.matched_rows == 7
    assert result.deleted_rows == 0
    assert db.execute_calls == 0


def test_purge_evaluation_reports_apply_deletes_rows() -> None:
    db = _DummyCountSession(count=4, rowcount=4)
    result = purge_evaluation_reports(
        db,  # type: ignore[arg-type]
        retention_days=60,
        report_type=None,
        dry_run=False,
        now_utc=datetime(2026, 3, 16, 9, 0, tzinfo=timezone.utc),
    )
    assert result.retention_days == 60
    assert result.report_type is None
    assert result.matched_rows == 4
    assert result.deleted_rows == 4
    assert db.execute_calls == 1


def test_purge_evaluation_reports_rejects_invalid_retention_days() -> None:
    db = _DummyCountSession(count=0)
    try:
        purge_evaluation_reports(db, retention_days=0)  # type: ignore[arg-type]
        assert False, 'Expected ValueError for invalid retention days'
    except ValueError as exc:
        assert 'retention_days must be >= 1' in str(exc)


def test_summarize_calibration_bins_and_errors():
    picks = [
        EvaluationPick(
            market='OU_2_5',
            structure_penalty=0.0,
            structure_tier='NONE',
            won=False,
            stake_units=10.0,
            profit_units=-10.0,
            ev_blended=0.02,
            composite_score=0.5,
            blended_prob=0.2,
        ),
        EvaluationPick(
            market='OU_2_5',
            structure_penalty=0.0,
            structure_tier='NONE',
            won=True,
            stake_units=10.0,
            profit_units=10.0,
            ev_blended=0.02,
            composite_score=0.5,
            blended_prob=0.4,
        ),
        EvaluationPick(
            market='OU_2_5',
            structure_penalty=0.0,
            structure_tier='NONE',
            won=False,
            stake_units=10.0,
            profit_units=-10.0,
            ev_blended=0.02,
            composite_score=0.5,
            blended_prob=0.6,
        ),
        EvaluationPick(
            market='OU_2_5',
            structure_penalty=0.0,
            structure_tier='NONE',
            won=True,
            stake_units=10.0,
            profit_units=10.0,
            ev_blended=0.02,
            composite_score=0.5,
            blended_prob=0.8,
        ),
    ]

    summary = summarize_calibration(picks, prob_attr='blended_prob', bins=2)
    assert summary['probability_field'] == 'blended_prob'
    assert summary['bins'] == 2
    assert summary['samples'] == 4
    assert abs(float(summary['brier_score']) - 0.2) < 1e-6
    assert abs(float(summary['ece']) - 0.2) < 1e-6
    assert abs(float(summary['max_abs_gap']) - 0.2) < 1e-6
    assert len(summary['by_bin']) == 2
    assert summary['by_bin'][0]['count'] == 2
    assert summary['by_bin'][1]['count'] == 2


def test_summarize_calibration_clamps_probabilities_and_defaults():
    picks = [
        EvaluationPick(
            market='MATCH_RESULT',
            structure_penalty=0.0,
            structure_tier='NONE',
            won=True,
            stake_units=10.0,
            profit_units=10.0,
            ev_blended=0.02,
            composite_score=0.5,
            model_prob=1.3,
        ),
        EvaluationPick(
            market='MATCH_RESULT',
            structure_penalty=0.0,
            structure_tier='NONE',
            won=False,
            stake_units=10.0,
            profit_units=-10.0,
            ev_blended=0.02,
            composite_score=0.5,
            model_prob=-0.4,
        ),
        EvaluationPick(
            market='MATCH_RESULT',
            structure_penalty=0.0,
            structure_tier='NONE',
            won=False,
            stake_units=10.0,
            profit_units=-10.0,
            ev_blended=0.02,
            composite_score=0.5,
            model_prob=None,
        ),
    ]

    summary = summarize_calibration(picks, prob_attr='model_prob', bins=1)
    assert summary['bins'] == 2
    assert summary['samples'] == 2
    assert abs(float(summary['brier_score']) - 0.0) < 1e-6
    assert abs(float(summary['ece']) - 0.0) < 1e-6
    assert abs(float(summary['max_abs_gap']) - 0.0) < 1e-6
    assert summary['by_bin'][0]['count'] == 1
    assert summary['by_bin'][1]['count'] == 1


def test_summarize_grouped_calibration_by_segment():
    picks = [
        EvaluationPick(
            market='OU_2_5',
            structure_penalty=0.0,
            structure_tier='NONE',
            won=True,
            stake_units=10.0,
            profit_units=10.0,
            ev_blended=0.02,
            composite_score=0.5,
            confidence_tier='HIGH',
            goal_feature_quality='FULL_XG',
            blended_prob=0.7,
        ),
        EvaluationPick(
            market='OU_2_5',
            structure_penalty=0.0,
            structure_tier='NONE',
            won=False,
            stake_units=10.0,
            profit_units=-10.0,
            ev_blended=0.02,
            composite_score=0.5,
            confidence_tier='LOW',
            goal_feature_quality='LEAGUE_FALLBACK',
            blended_prob=0.3,
        ),
    ]

    grouped = summarize_grouped_calibration(
        picks,
        key_fn=lambda p: p.confidence_tier,
        prob_attr='blended_prob',
        bins=4,
    )
    assert set(grouped.keys()) == {'HIGH', 'LOW'}
    assert grouped['HIGH']['samples'] == 1
    assert grouped['LOW']['samples'] == 1
    assert grouped['HIGH']['probability_field'] == 'blended_prob'
    assert grouped['LOW']['bins'] == 4


def test_compare_calibration_summaries_filtered_vs_all():
    filtered = {
        'samples': 20,
        'brier_score': 0.18,
        'ece': 0.07,
        'max_abs_gap': 0.16,
    }
    all_selections = {
        'samples': 50,
        'brier_score': 0.21,
        'ece': 0.09,
        'max_abs_gap': 0.20,
    }

    summary = compare_calibration_summaries(filtered, all_selections)
    assert summary['filtered_samples'] == 20
    assert summary['all_samples'] == 50
    assert abs(float(summary['sample_coverage_pct']) - 40.0) < 1e-6
    assert abs(float(summary['filtered_brier_score']) - 0.18) < 1e-6
    assert abs(float(summary['all_brier_score']) - 0.21) < 1e-6
    assert abs(float(summary['brier_score_gap']) + 0.03) < 1e-6
    assert abs(float(summary['filtered_ece']) - 0.07) < 1e-6
    assert abs(float(summary['all_ece']) - 0.09) < 1e-6
    assert abs(float(summary['ece_gap']) + 0.02) < 1e-6
    assert abs(float(summary['filtered_max_abs_gap']) - 0.16) < 1e-6
    assert abs(float(summary['all_max_abs_gap']) - 0.2) < 1e-6
    assert abs(float(summary['max_abs_gap_gap']) + 0.04) < 1e-6


def test_compare_grouped_calibration_summaries_unions_group_keys():
    filtered_grouped = {
        'HIGH': {'samples': 10, 'brier_score': 0.12, 'ece': 0.06, 'max_abs_gap': 0.15},
        'LOW': {'samples': 8, 'brier_score': 0.20, 'ece': 0.11, 'max_abs_gap': 0.24},
    }
    all_grouped = {
        'HIGH': {'samples': 20, 'brier_score': 0.14, 'ece': 0.07, 'max_abs_gap': 0.17},
        'MEDIUM': {'samples': 12, 'brier_score': 0.18, 'ece': 0.09, 'max_abs_gap': 0.21},
    }

    summary = compare_grouped_calibration_summaries(filtered_grouped, all_grouped)
    assert set(summary.keys()) == {'HIGH', 'LOW', 'MEDIUM'}
    assert summary['HIGH']['filtered_samples'] == 10
    assert summary['HIGH']['all_samples'] == 20
    assert abs(float(summary['HIGH']['sample_coverage_pct']) - 50.0) < 1e-6
    assert summary['LOW']['filtered_samples'] == 8
    assert summary['LOW']['all_samples'] == 0
    assert abs(float(summary['LOW']['sample_coverage_pct']) - 0.0) < 1e-6
    assert summary['MEDIUM']['filtered_samples'] == 0
    assert summary['MEDIUM']['all_samples'] == 12
    assert abs(float(summary['MEDIUM']['sample_coverage_pct']) - 0.0) < 1e-6


def test_build_report_snapshot_extracts_metadata():
    report = {
        'generated_at': '2026-03-06T20:00:00+00:00',
        'window': {'from': '2026-01-01T00:00:00+00:00', 'to': '2026-03-01T00:00:00+00:00'},
        'entry_hours_before_kickoff': 4.0,
        'competitions': ['PD', 'CL'],
        'matches_considered': 42,
        'overall': {
            'picks': 20,
            'hit_rate': 0.55,
            'roi_pct': 8.5,
            'avg_clv_proxy_pct': 1.2,
        },
    }
    snapshot = build_report_snapshot(report, report_type='structure_penalty_eval')
    assert snapshot.report_type == 'structure_penalty_eval'
    assert snapshot.matches_considered == 42
    assert snapshot.picks == 20
    assert abs(snapshot.hit_rate - 0.55) < 1e-6
    assert abs(snapshot.roi_pct - 8.5) < 1e-6
    assert abs(snapshot.avg_clv_proxy_pct - 1.2) < 1e-6
    assert snapshot.competitions == ['PD', 'CL']
    assert snapshot.window_from.isoformat() == '2026-01-01T00:00:00+00:00'
    assert snapshot.window_to.isoformat() == '2026-03-01T00:00:00+00:00'


def test_build_report_snapshot_defaults_on_missing_fields():
    now_before = datetime.now(timezone.utc)
    snapshot = build_report_snapshot({})
    now_after = datetime.now(timezone.utc)
    assert snapshot.report_type == 'structure_penalty_eval'
    assert snapshot.matches_considered == 0
    assert snapshot.picks == 0
    assert snapshot.hit_rate == 0.0
    assert snapshot.roi_pct == 0.0
    assert snapshot.avg_clv_proxy_pct == 0.0
    assert snapshot.competitions == []
    assert now_before <= snapshot.generated_at <= now_after


def test_find_report_snapshot_by_signature_matches_competitions_and_bins():
    row = EvaluationReport(
        id=11,
        report_type='structure_penalty_eval',
        generated_at=datetime(2026, 3, 11, 10, 0, tzinfo=timezone.utc),
        created_at=datetime(2026, 3, 11, 10, 1, tzinfo=timezone.utc),
        window_from=datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc),
        window_to=datetime(2026, 3, 1, 0, 0, tzinfo=timezone.utc),
        entry_hours_before_kickoff=6.0,
        competitions=['PD', 'CL'],
        report_payload={'calibration_bins': 12},
    )
    db = _DummyEvalDB([row])

    found = find_report_snapshot_by_signature(
        db,  # type: ignore[arg-type]
        report_type='structure_penalty_eval',
        window_from=datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc),
        window_to=datetime(2026, 3, 1, 0, 0, tzinfo=timezone.utc),
        entry_hours_before_kickoff=6.0,
        competitions=['CL', 'PD'],
        calibration_bins=12,
    )

    assert found is not None
    assert found.id == 11


def test_find_report_snapshot_by_signature_returns_none_on_bin_mismatch():
    row = EvaluationReport(
        id=13,
        report_type='structure_penalty_eval',
        generated_at=datetime(2026, 3, 11, 11, 0, tzinfo=timezone.utc),
        created_at=datetime(2026, 3, 11, 11, 1, tzinfo=timezone.utc),
        window_from=datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc),
        window_to=datetime(2026, 3, 1, 0, 0, tzinfo=timezone.utc),
        entry_hours_before_kickoff=6.0,
        competitions=['PD', 'CL'],
        report_payload={'calibration_bins': 10},
    )
    db = _DummyEvalDB([row])

    found = find_report_snapshot_by_signature(
        db,  # type: ignore[arg-type]
        report_type='structure_penalty_eval',
        window_from=datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc),
        window_to=datetime(2026, 3, 1, 0, 0, tzinfo=timezone.utc),
        entry_hours_before_kickoff=6.0,
        competitions=['PD', 'CL'],
        calibration_bins=12,
    )

    assert found is None


def test_list_evaluation_report_summaries_maps_rows_for_admin_contract() -> None:
    row = EvaluationReport(
        id=21,
        report_type='structure_penalty_eval',
        generated_at=datetime(2026, 3, 12, 9, 0, tzinfo=timezone.utc),
        created_at=datetime(2026, 3, 12, 9, 1, tzinfo=timezone.utc),
        window_from=datetime(2026, 2, 1, 0, 0, tzinfo=timezone.utc),
        window_to=datetime(2026, 3, 1, 0, 0, tzinfo=timezone.utc),
        entry_hours_before_kickoff=8.0,
        competitions=['PD', 'CL'],
        matches_considered=18,
        picks=6,
        hit_rate=0.5,
        roi_pct=4.2,
        avg_clv_proxy_pct=1.1,
        report_payload={},
    )
    db = _DummyEvalDB([row])

    response = list_evaluation_report_summaries(
        db,  # type: ignore[arg-type]
        limit=10,
        report_type='structure_penalty_eval',
    )

    assert len(response.items) == 1
    item = response.items[0]
    assert item.id == 21
    assert item.competitions == ['PD', 'CL']
    assert item.matches_considered == 18
    assert item.picks == 6
    assert abs(item.roi_pct - 4.2) < 1e-6


def test_get_evaluation_report_detail_normalizes_invalid_payload_blocks() -> None:
    row = EvaluationReport(
        id=22,
        report_type='structure_penalty_eval',
        generated_at=datetime(2026, 3, 12, 10, 0, tzinfo=timezone.utc),
        created_at=datetime(2026, 3, 12, 10, 1, tzinfo=timezone.utc),
        window_from=datetime(2026, 2, 1, 0, 0, tzinfo=timezone.utc),
        window_to=datetime(2026, 3, 1, 0, 0, tzinfo=timezone.utc),
        entry_hours_before_kickoff=6.0,
        competitions=['PD'],
        matches_considered=12,
        picks=4,
        hit_rate=0.25,
        roi_pct=-6.0,
        avg_clv_proxy_pct=0.0,
        report_payload=['invalid'],  # type: ignore[arg-type]
    )
    db = _DummyEvalDetailDB(row)

    response = get_evaluation_report_detail(
        db,  # type: ignore[arg-type]
        report_id=22,
    )

    assert response is not None
    assert response.summary.id == 22
    assert response.settlement_skip_reasons == {}
    assert response.report == {}
