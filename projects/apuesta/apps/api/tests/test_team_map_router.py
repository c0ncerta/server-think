from __future__ import annotations

from dataclasses import dataclass

from fastapi.testclient import TestClient

from app.database import get_db
from app.main import app
from app.models import Team


@dataclass
class _FakeTeamMap:
    id: int
    source: str
    source_name: str
    team_id: int


class _FakeDb:
    def __init__(self, team: Team | None) -> None:
        self.team = team
        self.commits = 0
        self.refreshed: list[object] = []

    def scalar(self, *_args, **_kwargs):
        return self.team

    def commit(self) -> None:
        self.commits += 1

    def refresh(self, row: object) -> None:
        self.refreshed.append(row)


def test_create_team_map_returns_mapping_payload(monkeypatch) -> None:
    db = _FakeDb(Team(id=7, official_name='Galatasaray', aliases=[]))

    def _fake_ensure_team_map(_db, *, source: str, source_name: str, team_id: int):
        assert source == 'odds-api'
        assert source_name == 'Galatasaray Istanbul'
        assert team_id == 7
        return _FakeTeamMap(id=11, source=source, source_name=source_name, team_id=team_id)

    app.dependency_overrides[get_db] = lambda: db
    monkeypatch.setattr('app.routers.team_map.ensure_team_map', _fake_ensure_team_map)
    try:
        client = TestClient(app, headers={'host': 'localhost'})
        response = client.post(
            '/api/v1/team-map',
            json={
                'source': 'odds-api',
                'source_name': 'Galatasaray Istanbul',
                'team_id': 7,
            },
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json() == {
        'id': 11,
        'source': 'odds-api',
        'source_name': 'Galatasaray Istanbul',
        'team_id': 7,
    }
    assert db.commits == 1
    assert len(db.refreshed) == 1


def test_create_team_map_returns_404_when_team_does_not_exist() -> None:
    db = _FakeDb(None)
    app.dependency_overrides[get_db] = lambda: db
    try:
        client = TestClient(app, headers={'host': 'localhost'})
        response = client.post(
            '/api/v1/team-map',
            json={
                'source': 'odds-api',
                'source_name': 'Unknown Team',
                'team_id': 999,
            },
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 404
    assert response.json()['detail'] == 'Team not found.'


def test_create_team_map_is_idempotent_for_same_source_and_name(monkeypatch) -> None:
    db = _FakeDb(Team(id=8, official_name='FC Bayern Munchen', aliases=[]))
    storage: dict[tuple[str, str], _FakeTeamMap] = {}

    def _fake_ensure_team_map(_db, *, source: str, source_name: str, team_id: int):
        key = (source, source_name)
        row = storage.get(key)
        if row is None:
            row = _FakeTeamMap(id=15, source=source, source_name=source_name, team_id=team_id)
            storage[key] = row
        return row

    app.dependency_overrides[get_db] = lambda: db
    monkeypatch.setattr('app.routers.team_map.ensure_team_map', _fake_ensure_team_map)
    try:
        client = TestClient(app, headers={'host': 'localhost'})
        first = client.post(
            '/api/v1/team-map',
            json={
                'source': 'odds-api',
                'source_name': 'Bayern Munich',
                'team_id': 8,
            },
        )
        second = client.post(
            '/api/v1/team-map',
            json={
                'source': 'odds-api',
                'source_name': 'Bayern Munich',
                'team_id': 8,
            },
        )
    finally:
        app.dependency_overrides.clear()

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json() == second.json()
    assert first.json()['id'] == 15
