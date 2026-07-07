from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import patch

from fastapi import HTTPException

from app.models import Competition, EvaluationReport, IngestDiagnosticsRun, Season, Team
from app.routers.admin import (
    admin_data_health,
    admin_unmapped_teams,
    admin_purge_evaluation_reports,
    admin_ingest_diagnostics_catalog,
    admin_market_catalog,
    admin_purge_ingest_diagnostics_runs,
)
from app.schemas import CompetitionCode, VerificationStatus
from app.services.evaluation_service import (
    EvaluationReportsPurgeResult,
    extract_settlement_skip_reasons,
    map_evaluation_report_summary,
)
from app.services.ingest_observability_service import (
    compute_drift_status,
    compute_ops_gate_status,
    IngestDiagnosticsPurgeResult,
    map_ingest_diagnostics_run_summary,
    merge_verification_status,
)
from app.services.market_catalog_service import collect_market_readiness_evidence
from app.services.odds_mapping_debug_service import build_odds_mapping_candidates, infer_odds_competition


def test_merge_verification_status_uses_highest_severity() -> None:
    assert merge_verification_status(VerificationStatus.PASS, VerificationStatus.WARN) == VerificationStatus.WARN
    assert merge_verification_status(VerificationStatus.WARN, VerificationStatus.FAIL) == VerificationStatus.FAIL
    assert merge_verification_status(VerificationStatus.PASS, VerificationStatus.PASS) == VerificationStatus.PASS


def test_compute_drift_status_pass_when_metrics_are_healthy() -> None:
    status, reasons = compute_drift_status(
        matches_in_window=12,
        matches_with_odds=8,
        coverage_pct=0.66,
        previous_matches_with_odds=10,
        delta_pct=0.20,
        refresh_partial_ratio=0.10,
        refresh_failed_ratio=0.0,
    )
    assert status == VerificationStatus.PASS
    assert reasons == []


def test_compute_drift_status_warn_when_coverage_or_delta_are_softly_degraded() -> None:
    status, reasons = compute_drift_status(
        matches_in_window=10,
        matches_with_odds=3,
        coverage_pct=0.30,
        previous_matches_with_odds=10,
        delta_pct=-0.25,
        refresh_partial_ratio=0.31,
        refresh_failed_ratio=0.0,
    )
    assert status == VerificationStatus.WARN
    assert reasons == [
        'matches_with_odds_drop_gt_20pct',
        'refresh_partial_ratio_warn',
        'weak_odds_coverage',
    ]


def test_compute_drift_status_fail_when_hard_thresholds_are_crossed() -> None:
    status, reasons = compute_drift_status(
        matches_in_window=10,
        matches_with_odds=2,
        coverage_pct=0.19,
        previous_matches_with_odds=12,
        delta_pct=-0.50,
        refresh_partial_ratio=0.65,
        refresh_failed_ratio=0.26,
    )
    assert status == VerificationStatus.FAIL
    assert reasons == [
        'low_odds_coverage',
        'matches_with_odds_drop_gt_40pct',
        'refresh_failed_ratio_high',
        'refresh_partial_ratio_high',
    ]


def test_compute_drift_status_warns_when_window_has_no_matches() -> None:
    status, reasons = compute_drift_status(
        matches_in_window=0,
        matches_with_odds=0,
        coverage_pct=0.0,
        previous_matches_with_odds=0,
        delta_pct=0.0,
        refresh_partial_ratio=0.0,
        refresh_failed_ratio=0.0,
    )
    assert status == VerificationStatus.WARN
    assert reasons == ['no_matches_in_window']


def test_compute_drift_status_warns_when_stale_scheduled_matches_exist() -> None:
    status, reasons = compute_drift_status(
        matches_in_window=8,
        matches_with_odds=5,
        coverage_pct=0.65,
        previous_matches_with_odds=7,
        delta_pct=0.10,
        refresh_partial_ratio=0.0,
        refresh_failed_ratio=0.0,
        stale_scheduled_matches=2,
    )
    assert status == VerificationStatus.WARN
    assert reasons == ['stale_scheduled_matches_present']


def test_compute_drift_status_warns_instead_of_failing_when_payload_is_externally_degraded() -> None:
    status, reasons = compute_drift_status(
        matches_in_window=4,
        matches_with_odds=0,
        coverage_pct=0.0,
        previous_matches_with_odds=5,
        delta_pct=-1.0,
        refresh_partial_ratio=0.0,
        refresh_failed_ratio=0.0,
        competition_payload_degraded=True,
        matches_present_but_no_odds=True,
    )
    assert status == VerificationStatus.WARN
    assert reasons == [
        'competition_payload_degraded',
        'matches_present_but_no_odds',
    ]


def test_compute_drift_status_surfaces_mapping_and_rate_limit_causes() -> None:
    status, reasons = compute_drift_status(
        matches_in_window=6,
        matches_with_odds=0,
        coverage_pct=0.0,
        previous_matches_with_odds=3,
        delta_pct=-1.0,
        refresh_partial_ratio=0.0,
        refresh_failed_ratio=0.0,
        mapping_coverage_low=True,
        provider_rate_limited=True,
        matches_present_but_no_odds=True,
    )
    assert status == VerificationStatus.WARN
    assert reasons == [
        'mapping_coverage_low',
        'matches_present_but_no_odds',
        'provider_rate_limited',
    ]


def test_compute_drift_status_downgrades_partial_failures_when_provider_payload_is_sparse() -> None:
    status, reasons = compute_drift_status(
        matches_in_window=8,
        matches_with_odds=0,
        coverage_pct=0.0,
        previous_matches_with_odds=6,
        delta_pct=-1.0,
        refresh_partial_ratio=0.65,
        refresh_failed_ratio=0.30,
        market_unavailable_count=4,
        bookmaker_empty_payload_count=7,
        matches_present_but_no_odds=True,
    )
    assert status == VerificationStatus.WARN
    assert reasons == [
        'bookmaker_empty_payload',
        'market_unavailable',
        'matches_present_but_no_odds',
        'refresh_failed_ratio_high',
        'refresh_partial_ratio_high',
    ]


def test_compute_ops_gate_status_pass_when_all_sources_are_pass() -> None:
    status, reasons, recommendations = compute_ops_gate_status(
        pipeline_status=VerificationStatus.PASS,
        data_health_statuses={'PD': VerificationStatus.PASS, 'CL': VerificationStatus.PASS},
        drift_statuses={'PD': VerificationStatus.PASS, 'CL': VerificationStatus.PASS},
    )
    assert status == VerificationStatus.PASS
    assert reasons == []
    assert recommendations == []


def test_compute_ops_gate_status_warn_when_any_source_warn() -> None:
    status, reasons, recommendations = compute_ops_gate_status(
        pipeline_status=VerificationStatus.WARN,
        data_health_statuses={'PD': VerificationStatus.WARN},
        drift_statuses={'PD': VerificationStatus.PASS},
    )
    assert status == VerificationStatus.WARN
    assert reasons == [
        'data_health_warn::PD',
        'pipeline_overall_warn',
    ]
    assert recommendations == [
        'Revisa `admin/pipeline-verification` para identificar la fase exacta degradada.',
        'Prioriza `admin/data-health` en competiciones con WARN/FAIL y relanza refresh/backfill donde falte cobertura.',
    ]


def test_compute_ops_gate_status_fail_when_any_source_fail() -> None:
    status, reasons, recommendations = compute_ops_gate_status(
        pipeline_status=VerificationStatus.PASS,
        data_health_statuses={'PD': VerificationStatus.FAIL, 'CL': VerificationStatus.WARN},
        drift_statuses={'PD': VerificationStatus.FAIL},
    )
    assert status == VerificationStatus.FAIL
    assert reasons == [
        'data_health_fail::PD',
        'data_health_warn::CL',
        'drift_fail::PD',
    ]
    assert recommendations == [
        'Prioriza `admin/data-health` en competiciones con WARN/FAIL y relanza refresh/backfill donde falte cobertura.',
        'Consulta `admin/drift-monitor` para caída de cobertura y ratio de refresh partial/failed antes de activar picks.',
    ]


def test_compute_ops_gate_status_keeps_cl_fail_non_blocking() -> None:
    status, reasons, recommendations = compute_ops_gate_status(
        pipeline_status=VerificationStatus.PASS,
        data_health_statuses={'PD': VerificationStatus.PASS, 'CL': VerificationStatus.FAIL},
        drift_statuses={'PD': VerificationStatus.PASS, 'CL': VerificationStatus.FAIL},
    )
    assert status == VerificationStatus.WARN
    assert reasons == [
        'data_health_warn::CL',
        'drift_warn::CL',
    ]
    assert recommendations == [
        'Prioriza `admin/data-health` en competiciones con WARN/FAIL y relanza refresh/backfill donde falte cobertura.',
        'Consulta `admin/drift-monitor` para caída de cobertura y ratio de refresh partial/failed antes de activar picks.',
    ]


def test_build_odds_mapping_candidates_ranks_exact_match_first() -> None:
    teams = [
        Team(id=1, official_name='Real Madrid CF', aliases=['Real Madrid']),
        Team(id=2, official_name='Getafe CF', aliases=['Getafe']),
    ]
    candidates = build_odds_mapping_candidates('Real Madrid', teams, limit=3)
    assert candidates
    assert candidates[0].team_id == 1
    assert candidates[0].match_reason in {'canonical_exact', 'canonical_substring'}


def test_build_odds_mapping_candidates_ignores_short_alias_substring_collisions() -> None:
    teams = [
        Team(id=1, official_name='Deportivo Alavés', aliases=['ALA', 'ATA']),
    ]
    candidates = build_odds_mapping_candidates('Atalanta BC', teams, limit=3)
    assert candidates == []


def test_infer_odds_competition_avoids_championship_false_positive() -> None:
    assert infer_odds_competition('Wales - Cymru Championship, North') is None
    assert infer_odds_competition('Chile - Primera B') is None
    assert infer_odds_competition('Spain - LaLiga 2') is None
    assert infer_odds_competition('UEFA Champions League') == 'CL'
    assert infer_odds_competition('England - Premier League') == 'EPL'
    assert infer_odds_competition('EPL') == 'EPL'
    assert infer_odds_competition('England - Premier League 2') is None


def test_evaluation_report_summary_maps_model_fields() -> None:
    row = EvaluationReport(
        id=7,
        report_type='structure_penalty_eval',
        generated_at=datetime(2026, 3, 6, 20, 0, tzinfo=timezone.utc),
        created_at=datetime(2026, 3, 6, 20, 1, tzinfo=timezone.utc),
        window_from=datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc),
        window_to=datetime(2026, 3, 1, 0, 0, tzinfo=timezone.utc),
        entry_hours_before_kickoff=6.0,
        competitions=['PD', 'CL'],
        matches_considered=50,
        picks=28,
        hit_rate=0.57,
        roi_pct=9.3,
        avg_clv_proxy_pct=1.1,
        report_payload={'overall': {'picks': 28}},
    )

    summary = map_evaluation_report_summary(row)
    assert summary.id == 7
    assert summary.report_type == 'structure_penalty_eval'
    assert summary.competitions == ['PD', 'CL']
    assert summary.matches_considered == 50
    assert summary.picks == 28
    assert abs(summary.hit_rate - 0.57) < 1e-9
    assert abs(summary.roi_pct - 9.3) < 1e-9
    assert abs(summary.avg_clv_proxy_pct - 1.1) < 1e-9


def test_extract_settlement_skip_reasons_filters_and_sorts_values() -> None:
    payload = {
        'settlement_skip_reasons': {
            'experimental_market_settlement_not_implemented': 4,
            'missing_final_score': '2',
            'negative_value': -1,
            'invalid_value': 'x',
            '': 1,
        }
    }
    parsed = extract_settlement_skip_reasons(payload)
    assert parsed == {
        'experimental_market_settlement_not_implemented': 4,
        'missing_final_score': 2,
    }


def test_extract_settlement_skip_reasons_handles_missing_block() -> None:
    assert extract_settlement_skip_reasons({'overall': {'picks': 3}}) == {}


def test_ingest_diagnostics_run_summary_maps_model_fields() -> None:
    row = IngestDiagnosticsRun(
        id=11,
        refreshed_at=datetime(2026, 3, 6, 21, 45, tzinfo=timezone.utc),
        created_at=datetime(2026, 3, 6, 21, 46, tzinfo=timezone.utc),
        diagnostics_version='v1',
        season=2025,
        competitions=['PD', 'CL'],
        markets=['OU_2_5', 'MATCH_RESULT'],
        refresh_matches=True,
        refresh_odds=True,
        warnings=['provider=odds-api.io code=http_429'],
        diagnostics_summary={'odds_discard_total': 3},
        diagnostics_payload={'odds-api.io': {'discard_rate_limited': 1}},
        matches_upserted_total=20,
        odds_snapshots_inserted_total=34,
        odds_discard_total=3,
        odds_rate_limited_runs=1,
    )

    summary = map_ingest_diagnostics_run_summary(row)
    assert summary.id == 11
    assert summary.season == 2025
    assert summary.competitions == ['PD', 'CL']
    assert summary.markets == ['OU_2_5', 'MATCH_RESULT']
    assert summary.warnings_count == 1
    assert summary.matches_upserted_total == 20
    assert summary.odds_snapshots_inserted_total == 34
    assert summary.odds_discard_total == 3
    assert summary.odds_rate_limited_runs == 1


def test_admin_ingest_diagnostics_catalog_returns_v1_metadata() -> None:
    response = admin_ingest_diagnostics_catalog('v1')
    assert response.diagnostics_version == 'v1'
    assert any(item.key == 'odds_discard_total' for item in response.stable_summary_keys)
    assert 'events_with_market__{market}' in response.raw_dynamic_key_patterns


def test_admin_ingest_diagnostics_catalog_rejects_invalid_version() -> None:
    try:
        admin_ingest_diagnostics_catalog('v2')
        assert False, 'Expected HTTPException for unsupported catalog version'
    except HTTPException as exc:
        assert exc.status_code == 400


class _DummyScalarResult:
    def __init__(self, rows: list[object]) -> None:
        self._rows = rows

    def all(self) -> list[object]:
        return self._rows


class _DummyReadinessDB:
    def __init__(self, scalar_rows: list[list[object]]) -> None:
        self._scalar_rows = scalar_rows

    def scalars(self, _stmt: object) -> _DummyScalarResult:
        rows = self._scalar_rows.pop(0) if self._scalar_rows else []
        return _DummyScalarResult(rows)


def test_collect_market_readiness_evidence_accumulates_operational_signals() -> None:
    now = datetime(2026, 3, 7, 1, 0, tzinfo=timezone.utc)
    ingest_rows = [
        IngestDiagnosticsRun(
            id=1,
            refreshed_at=now,
            season=2025,
            diagnostics_payload={
                'odds-api.io': {
                    'events_with_market__corners_ou_9_5': 3,
                    'odds_snapshots_inserted_market__corners_ou_9_5': 2,
                    'events_with_market__cards_ou_4_5': 1,
                }
            },
        )
    ]
    eval_rows = [
        EvaluationReport(
            id=21,
            report_type='structure_penalty_eval',
            generated_at=now,
            created_at=now,
            window_from=datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc),
            window_to=now,
            entry_hours_before_kickoff=6.0,
            competitions=['PD'],
            report_payload={
                'by_market': {
                    'CORNERS_OU_9_5': {'picks': 2},
                },
                'experimental_dry_run': {
                    'configured_markets': ['CORNERS_OU_9_5', 'CARDS_OU_4_5'],
                    'candidates': 5,
                    'settled': 0,
                    'skip_reasons': {'experimental_market_settlement_not_implemented': 5},
                },
            },
        )
    ]
    db = _DummyReadinessDB([ingest_rows, eval_rows])

    evidence = collect_market_readiness_evidence(db)  # type: ignore[arg-type]
    corners = evidence['CORNERS_OU_9_5']
    cards = evidence['CARDS_OU_4_5']

    assert corners['ingest_runs_with_market_payload'] == 1
    assert corners['ingest_runs_with_market_snapshots'] == 1
    assert corners['pricing_runs_with_market'] == 1
    assert corners['dry_run_reports_with_market'] == 1
    assert corners['dry_run_reports_with_candidates'] == 1
    assert corners['dry_run_reports_with_settlement_stub'] == 1
    assert corners['settlement_runs_with_market'] == 0

    assert cards['ingest_runs_with_market_payload'] == 1
    assert cards['ingest_runs_with_market_snapshots'] == 0
    assert cards['pricing_runs_with_market'] == 0
    assert cards['dry_run_reports_with_market'] == 1
    assert cards['dry_run_reports_with_candidates'] == 1
    assert cards['dry_run_reports_with_settlement_stub'] == 1
    assert cards['settlement_runs_with_market'] == 0


def test_admin_market_catalog_includes_production_and_experimental_metadata() -> None:
    with patch(
        'app.routers.admin.collect_market_readiness_evidence',
        return_value={
            'CORNERS_OU_9_5': {
                'ingest_runs_with_market_snapshots': 2,
                'pricing_runs_with_market': 1,
                'settlement_runs_with_market': 1,
            }
        },
    ):
        response = admin_market_catalog(include_experimental=True, db=object())  # type: ignore[arg-type]
    by_key = {item.key: item for item in response.items}
    assert 'OU_2_5' in by_key
    assert by_key['OU_2_5'].support_level.value == 'production'
    assert by_key['OU_2_5'].configured_enabled is True
    assert by_key['OU_2_5'].readiness.ready_for_activation is True
    assert by_key['OU_2_5'].enabled is True
    assert by_key['OU_2_5'].activation_reason == 'production_supported'
    assert by_key['OU_2_5'].readiness.blockers == []
    assert by_key['OU_2_5'].readiness.evidence.ingest_runs_with_market_payload == 0
    assert 'CORNERS_OU_9_5' in by_key
    assert by_key['CORNERS_OU_9_5'].support_level.value == 'experimental'
    assert by_key['CORNERS_OU_9_5'].configured_enabled is True
    assert by_key['CORNERS_OU_9_5'].enabled is True
    assert by_key['CORNERS_OU_9_5'].readiness.ingestion.ready is True
    assert by_key['CORNERS_OU_9_5'].readiness.pricing.ready is True
    assert by_key['CORNERS_OU_9_5'].readiness.settlement.ready is True
    assert by_key['CORNERS_OU_9_5'].readiness.ready_for_activation is True
    assert by_key['CORNERS_OU_9_5'].activation_reason == 'experimental_enabled_by_readiness_policy'
    assert by_key['CORNERS_OU_9_5'].readiness.blockers == []
    assert by_key['CORNERS_OU_9_5'].readiness.evidence.ingest_runs_with_market_snapshots == 2


def test_admin_market_catalog_can_hide_experimental_entries() -> None:
    with patch('app.routers.admin.collect_market_readiness_evidence', return_value={}):
        response = admin_market_catalog(include_experimental=False, db=object())  # type: ignore[arg-type]
    assert response.items
    assert all(item.support_level.value == 'production' for item in response.items)
    assert all(item.readiness.ready_for_activation for item in response.items)


class _DummyDB:
    def __init__(self) -> None:
        self.commits = 0

    def commit(self) -> None:
        self.commits += 1


class _SequentialScalarDB:
    def __init__(self, scalar_values: list[object]) -> None:
        self._scalar_values = list(scalar_values)

    def scalar(self, *_args, **_kwargs) -> object:
        if not self._scalar_values:
            raise AssertionError('Unexpected scalar() call in test.')
        return self._scalar_values.pop(0)


def test_admin_purge_ingest_diagnostics_runs_returns_summary_and_commits() -> None:
    db = _DummyDB()
    with patch(
        'app.routers.admin.purge_ingest_diagnostics_runs',
        return_value=IngestDiagnosticsPurgeResult(
            retention_days=30,
            cutoff_utc=datetime(2026, 2, 5, 0, 0, tzinfo=timezone.utc),
            diagnostics_version='v1',
            dry_run=False,
            matched_rows=8,
            deleted_rows=8,
        ),
    ):
        response = admin_purge_ingest_diagnostics_runs(
            retention_days=30,
            diagnostics_version='v1',
            dry_run=False,
            db=db,  # type: ignore[arg-type]
        )
    assert response.retention_days == 30
    assert response.dry_run is False
    assert response.matched_rows == 8
    assert response.deleted_rows == 8
    assert db.commits == 1


def test_admin_purge_ingest_diagnostics_runs_maps_value_error_to_http_400() -> None:
    db = _DummyDB()
    with patch(
        'app.routers.admin.purge_ingest_diagnostics_runs',
        side_effect=ValueError('retention_days must be >= 1, got 0'),
    ):
        try:
            admin_purge_ingest_diagnostics_runs(
                retention_days=1,
                diagnostics_version=None,
                dry_run=True,
                db=db,  # type: ignore[arg-type]
            )
            assert False, 'Expected HTTPException for invalid retention config'
        except HTTPException as exc:
            assert exc.status_code == 400


def test_admin_data_health_exposes_stale_scheduled_matches() -> None:
    now = datetime(2026, 3, 16, 2, 0, tzinfo=timezone.utc)
    competition = Competition(id=1, code='PD', name='LaLiga')
    season = Season(id=2, competition_id=1, year_start=2025, year_end=2026)
    market_pairs: list[object] = []
    for _ in range(10):
        market_pairs.extend([1, now])

    db = _SequentialScalarDB([
        competition,
        season,
        12,  # matches_total
        5,   # finished_matches
        4,   # finished_with_xg
        3,   # upcoming_matches
        2,   # stale_scheduled_matches
        2,   # upcoming_with_odds
        *market_pairs,
        now,  # last_football_sync
        now,  # last_odds_snapshot
        now,  # last_sportmonks_ingest
    ])

    response = admin_data_health(
        season=2025,
        competitions=[CompetitionCode.PD],
        odds_lookback_hours=48,
        upcoming_window_days=7,
        db=db,  # type: ignore[arg-type]
    )

    assert response.items[0].competition == CompetitionCode.PD
    assert response.items[0].stale_scheduled_matches == 2


class _ExecuteOnlyDB:
    def __init__(self, rows: list[object]) -> None:
        self._rows = rows

    def execute(self, *_args, **_kwargs):
        class _Result:
            def __init__(self, rows: list[object]) -> None:
                self._rows = rows

            def all(self) -> list[object]:
                return self._rows

        return _Result(self._rows)


def test_admin_unmapped_teams_exposes_extracted_warning_rows() -> None:
    row = type(
        'Row',
        (),
        {
            'source_team_name': 'Bayer Leverkusen',
            'occurrences': 4,
            'last_seen_at': datetime(2026, 3, 16, 4, 5, 30, tzinfo=timezone.utc),
            'mapped_team_id': None,
            'mapped_team_name': None,
        },
    )()
    response = admin_unmapped_teams(
        lookback_days=14,
        db=_ExecuteOnlyDB([row]),  # type: ignore[arg-type]
    )

    assert response.lookback_days == 14
    assert len(response.items) == 1
    assert response.items[0].source_team_name == 'Bayer Leverkusen'
    assert response.items[0].occurrences == 4


def test_admin_purge_evaluation_reports_returns_summary_and_commits() -> None:
    db = _DummyDB()
    with patch(
        'app.routers.admin.purge_evaluation_reports',
        return_value=EvaluationReportsPurgeResult(
            retention_days=90,
            cutoff_utc=datetime(2025, 12, 16, 0, 0, tzinfo=timezone.utc),
            report_type='structure_penalty_eval',
            dry_run=False,
            matched_rows=6,
            deleted_rows=6,
        ),
    ):
        response = admin_purge_evaluation_reports(
            retention_days=90,
            report_type='structure_penalty_eval',
            dry_run=False,
            db=db,  # type: ignore[arg-type]
        )
    assert response.retention_days == 90
    assert response.report_type == 'structure_penalty_eval'
    assert response.dry_run is False
    assert response.matched_rows == 6
    assert response.deleted_rows == 6
    assert db.commits == 1


def test_admin_purge_evaluation_reports_maps_value_error_to_http_400() -> None:
    db = _DummyDB()
    with patch(
        'app.routers.admin.purge_evaluation_reports',
        side_effect=ValueError('retention_days must be >= 1, got 0'),
    ):
        try:
            admin_purge_evaluation_reports(
                retention_days=1,
                report_type=None,
                dry_run=True,
                db=db,  # type: ignore[arg-type]
            )
            assert False, 'Expected HTTPException for invalid retention config'
        except HTTPException as exc:
            assert exc.status_code == 400
