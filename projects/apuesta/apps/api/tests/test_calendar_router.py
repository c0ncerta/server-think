from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.database import get_db
from app.main import app
from app.models import MatchStatus


class _FakeResult:
    def __init__(self, rows: list[object]) -> None:
        self._rows = rows

    def all(self) -> list[object]:
        return self._rows


class _FakeDb:
    def __init__(self, rows: list[object]) -> None:
        self.rows = rows
        self.last_stmt = None

    def execute(self, stmt):
        self.last_stmt = stmt
        return _FakeResult(self.rows)


def test_calendar_excludes_postponed_matches_in_query() -> None:
    scheduled_match = SimpleNamespace(
        id=2,
        external_id='538092',
        kickoff_utc=datetime(2026, 3, 21, 12, 30, tzinfo=timezone.utc),
        status=SimpleNamespace(value='SCHEDULED'),
        matchday=31,
        home_goals=None,
        away_goals=None,
    )
    db = _FakeDb(
        [
            SimpleNamespace(
                Match=scheduled_match,
                code='EPL',
                name='Premier League',
                home_name='Brighton & Hove Albion FC',
                away_name='Liverpool FC',
                home_crest=None,
                away_crest=None,
            )
        ]
    )

    app.dependency_overrides[get_db] = lambda: db
    try:
        client = TestClient(app, headers={'host': 'localhost'})
        response = client.get(
            '/api/v1/calendar',
            params={
                'competition': 'EPL',
                'from': '2026-03-20T00:00:00Z',
                'to': '2026-03-22T00:00:00Z',
            },
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert [item['external_id'] for item in response.json()['items']] == ['538092']

    compiled = db.last_stmt.compile()
    assert MatchStatus.POSTPONED in compiled.params.values()
