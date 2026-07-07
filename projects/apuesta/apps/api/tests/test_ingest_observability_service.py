from __future__ import annotations

from datetime import datetime, timezone

from app.services.ingest_observability_service import (
    build_ingest_diagnostics_snapshot,
    get_ingest_diagnostics_run_detail,
    list_ingest_diagnostics_runs,
    purge_ingest_diagnostics_runs,
)
from app.models import IngestDiagnosticsRun


def test_build_ingest_diagnostics_snapshot_derives_totals_and_normalizes() -> None:
    snapshot = build_ingest_diagnostics_snapshot(
        refreshed_at=datetime(2026, 3, 6, 21, 40, tzinfo=timezone.utc),
        season=2025,
        competitions=['PD', 'CL', ''],
        markets=['OU_2_5', 'MATCH_RESULT'],
        refresh_matches=True,
        refresh_odds=False,
        warnings=['provider=odds-api.io code=http_429', ''],
        diagnostics_version='v1',
        diagnostics_summary={
            'football_matches_upserted': 12,
            'odds_snapshots_inserted': 25,
            'odds_discard_total': 4,
            'odds_rate_limited_runs': 1,
        },
        diagnostics_payload={
            'odds-api.io': {
                'events_received': 10,
                'discard_rate_limited': 1,
            },
        },
    )
    assert snapshot.season == 2025
    assert snapshot.competitions == ['PD', 'CL']
    assert snapshot.markets == ['OU_2_5', 'MATCH_RESULT']
    assert snapshot.warnings == ['provider=odds-api.io code=http_429']
    assert snapshot.matches_upserted_total == 12
    assert snapshot.odds_snapshots_inserted_total == 25
    assert snapshot.odds_discard_total == 4
    assert snapshot.odds_rate_limited_runs == 1
    assert snapshot.diagnostics_payload['odds-api.io']['discard_rate_limited'] == 1


def test_build_ingest_diagnostics_snapshot_handles_invalid_inputs() -> None:
    snapshot = build_ingest_diagnostics_snapshot(
        refreshed_at=None,
        season=1999,
        competitions=[],
        markets=[],
        refresh_matches=False,
        refresh_odds=False,
        warnings=[],
        diagnostics_version='',
        diagnostics_summary={'odds_snapshots_inserted': 'invalid'},
        diagnostics_payload={'odds-api.io': {'events_received': 'x'}},
    )
    assert snapshot.season == 2000
    assert snapshot.diagnostics_version == 'v1'
    assert snapshot.odds_snapshots_inserted_total == 0
    assert snapshot.diagnostics_payload['odds-api.io']['events_received'] == 0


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


class _DummyScalarResult:
    def __init__(self, rows: list[IngestDiagnosticsRun]) -> None:
        self._rows = rows

    def all(self) -> list[IngestDiagnosticsRun]:
        return self._rows


class _DummyListSession:
    def __init__(self, rows: list[IngestDiagnosticsRun]) -> None:
        self._rows = rows

    def scalars(self, *_args, **_kwargs) -> _DummyScalarResult:
        return _DummyScalarResult(self._rows)


class _DummyDetailSession:
    def __init__(self, row: IngestDiagnosticsRun | None) -> None:
        self._row = row

    def get(self, *_args, **_kwargs) -> IngestDiagnosticsRun | None:
        return self._row


def test_purge_ingest_diagnostics_runs_dry_run_does_not_delete() -> None:
    db = _DummyCountSession(count=12, rowcount=12)
    result = purge_ingest_diagnostics_runs(
        db,
        retention_days=30,
        diagnostics_version='v1',
        dry_run=True,
        now_utc=datetime(2026, 3, 6, 22, 0, tzinfo=timezone.utc),
    )
    assert result.retention_days == 30
    assert result.diagnostics_version == 'v1'
    assert result.matched_rows == 12
    assert result.deleted_rows == 0
    assert db.execute_calls == 0


def test_purge_ingest_diagnostics_runs_apply_deletes_rows() -> None:
    db = _DummyCountSession(count=5, rowcount=5)
    result = purge_ingest_diagnostics_runs(
        db,
        retention_days=14,
        diagnostics_version=None,
        dry_run=False,
        now_utc=datetime(2026, 3, 6, 22, 0, tzinfo=timezone.utc),
    )
    assert result.retention_days == 14
    assert result.diagnostics_version is None
    assert result.matched_rows == 5
    assert result.deleted_rows == 5
    assert db.execute_calls == 1


def test_purge_ingest_diagnostics_runs_rejects_invalid_retention_days() -> None:
    db = _DummyCountSession(count=0)
    try:
        purge_ingest_diagnostics_runs(db, retention_days=0)
        assert False, 'Expected ValueError for invalid retention days'
    except ValueError as exc:
        assert 'retention_days must be >= 1' in str(exc)


def test_list_ingest_diagnostics_runs_normalizes_row_summary_fields() -> None:
    row = IngestDiagnosticsRun(
        id=31,
        refreshed_at=datetime(2026, 3, 6, 21, 45, tzinfo=timezone.utc),
        created_at=datetime(2026, 3, 6, 21, 46, tzinfo=timezone.utc),
        diagnostics_version='v1',
        season=2025,
        competitions=['PD', 2, ''],  # type: ignore[list-item]
        markets=['OU_2_5', None],  # type: ignore[list-item]
        refresh_matches=True,
        refresh_odds=False,
        warnings='invalid',  # type: ignore[arg-type]
        diagnostics_summary={'odds_discard_total': 3},
        diagnostics_payload={'odds-api.io': {'discard_rate_limited': 1}},
        matches_upserted_total=-4,
        odds_snapshots_inserted_total=11,
        odds_discard_total=-2,
        odds_rate_limited_runs=-1,
    )
    db = _DummyListSession([row])

    response = list_ingest_diagnostics_runs(
        db,  # type: ignore[arg-type]
        limit=20,
        diagnostics_version=' v1 ',
    )

    assert len(response.items) == 1
    item = response.items[0]
    assert item.id == 31
    assert item.competitions == ['PD', '2', '']
    assert item.markets == ['OU_2_5', 'None']
    assert item.warnings_count == 0
    assert item.matches_upserted_total == 0
    assert item.odds_snapshots_inserted_total == 11
    assert item.odds_discard_total == 0
    assert item.odds_rate_limited_runs == 0


def test_get_ingest_diagnostics_run_detail_returns_safe_defaults_for_invalid_payloads() -> None:
    row = IngestDiagnosticsRun(
        id=32,
        refreshed_at=datetime(2026, 3, 6, 22, 0, tzinfo=timezone.utc),
        created_at=datetime(2026, 3, 6, 22, 1, tzinfo=timezone.utc),
        diagnostics_version='v1',
        season=2025,
        competitions=['PD'],
        markets=['MATCH_RESULT'],
        refresh_matches=True,
        refresh_odds=True,
        warnings='invalid',  # type: ignore[arg-type]
        diagnostics_summary=['bad'],  # type: ignore[arg-type]
        diagnostics_payload=['bad'],  # type: ignore[arg-type]
        matches_upserted_total=8,
        odds_snapshots_inserted_total=14,
        odds_discard_total=1,
        odds_rate_limited_runs=0,
    )
    db = _DummyDetailSession(row)

    response = get_ingest_diagnostics_run_detail(
        db,  # type: ignore[arg-type]
        run_id=32,
    )

    assert response is not None
    assert response.summary.id == 32
    assert response.warnings == []
    assert response.diagnostics_summary == {}
    assert response.diagnostics == {}
