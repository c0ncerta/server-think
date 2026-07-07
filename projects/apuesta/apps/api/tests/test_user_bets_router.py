from __future__ import annotations

from datetime import datetime, timezone

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.database import get_db
from app.dependencies import verify_admin
from app.main import app
from app.routers.user_bets import create_user_bets, list_user_bets, user_bets_pnl
from app.schemas import UserBetCreateItem, UserBetsCreateRequest
from app.services.user_bet_settlement_service import settle_pending_user_bets


def _setup_user_bets_sqlite_session() -> Session:
    engine = create_engine(
        'sqlite+pysqlite://',
        connect_args={'check_same_thread': False},
        poolclass=StaticPool,
        future=True,
    )
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                CREATE TABLE matches (
                    id INTEGER PRIMARY KEY,
                    external_id TEXT NOT NULL,
                    competition_id INTEGER NOT NULL,
                    season_id INTEGER NOT NULL,
                    kickoff_utc DATETIME NOT NULL,
                    status TEXT NOT NULL,
                    matchday INTEGER,
                    home_team_id INTEGER NOT NULL,
                    away_team_id INTEGER NOT NULL,
                    home_goals INTEGER,
                    away_goals INTEGER,
                    home_xg FLOAT,
                    away_xg FLOAT,
                    source TEXT NOT NULL,
                    last_synced_at DATETIME NOT NULL
                )
                """
            )
        )
        conn.execute(
            text(
                """
                CREATE TABLE user_bets (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    confirmation_id TEXT NOT NULL,
                    match_id INTEGER NOT NULL,
                    home_team TEXT NOT NULL,
                    away_team TEXT NOT NULL,
                    kickoff_utc DATETIME NOT NULL,
                    market TEXT NOT NULL,
                    selection TEXT NOT NULL,
                    odds FLOAT NOT NULL,
                    fair_odds FLOAT NOT NULL,
                    ev_pct FLOAT NOT NULL,
                    edge_pct FLOAT NOT NULL,
                    confidence TEXT NOT NULL,
                    stake FLOAT NOT NULL,
                    confirmed_at DATETIME NOT NULL,
                    settled BOOLEAN NOT NULL DEFAULT 0,
                    won BOOLEAN,
                    home_goals INTEGER,
                    away_goals INTEGER,
                    settled_at DATETIME,
                    profit FLOAT,
                    skip_reason TEXT,
                    CONSTRAINT uq_user_bets_confirmation_match_market_selection UNIQUE (confirmation_id, match_id, market, selection),
                    CONSTRAINT ck_user_bets_market CHECK (market IN ('OU_0_5','OU_1_5','OU_2_5','OU_3_5','OU_4_5','MATCH_RESULT','BTTS')),
                    CONSTRAINT ck_user_bets_selection CHECK (selection IN ('OVER','UNDER','HOME','DRAW','AWAY','YES','NO'))
                )
                """
            )
        )
    return Session(engine)


def _insert_match(
    db: Session,
    *,
    match_id: int = 1,
    kickoff_utc: datetime,
    status: str = 'SCHEDULED',
    home_goals: int | None = None,
    away_goals: int | None = None,
) -> None:
    db.execute(
        text(
            """
            INSERT INTO matches (
                id, external_id, competition_id, season_id, kickoff_utc, status,
                home_team_id, away_team_id, home_goals, away_goals, source, last_synced_at
            ) VALUES (
                :id, :external_id, :competition_id, :season_id, :kickoff_utc, :status,
                :home_team_id, :away_team_id, :home_goals, :away_goals, :source, :last_synced_at
            )
            """
        ),
        {
            'id': match_id,
            'external_id': f'ext-{match_id}',
            'competition_id': 1,
            'season_id': 1,
            'kickoff_utc': kickoff_utc,
            'status': status,
            'home_team_id': 10,
            'away_team_id': 20,
            'home_goals': home_goals,
            'away_goals': away_goals,
            'source': 'test',
            'last_synced_at': kickoff_utc,
        },
    )


def _insert_bet(
    db: Session,
    *,
    confirmation_id: str,
    match_id: int = 1,
    market: str,
    selection: str,
    settled: bool = False,
    won: bool | None = None,
    profit: float | None = None,
    skip_reason: str | None = None,
) -> None:
    kickoff_utc = db.execute(text('SELECT kickoff_utc FROM matches WHERE id = :id'), {'id': match_id}).scalar_one()
    db.execute(
        text(
            """
            INSERT INTO user_bets (
                confirmation_id, match_id, home_team, away_team, kickoff_utc, market, selection,
                odds, fair_odds, ev_pct, edge_pct, confidence, stake, confirmed_at,
                settled, won, profit, skip_reason
            ) VALUES (
                :confirmation_id, :match_id, 'Home', 'Away', :kickoff_utc, :market, :selection,
                2.5, 2.2, 8.0, 5.0, 'HIGH', 1.5, :confirmed_at,
                :settled, :won, :profit, :skip_reason
            )
            """
        ),
        {
            'confirmation_id': confirmation_id,
            'match_id': match_id,
            'kickoff_utc': kickoff_utc,
            'market': market,
            'selection': selection,
            'confirmed_at': datetime(2026, 3, 13, 12, 0, tzinfo=timezone.utc),
            'settled': settled,
            'won': won,
            'profit': profit,
            'skip_reason': skip_reason,
        },
    )


def test_create_user_bets_persists_unsettled_rows() -> None:
    db = _setup_user_bets_sqlite_session()
    kickoff = datetime(2099, 3, 14, 12, 0, tzinfo=timezone.utc)
    _insert_match(db, match_id=1, kickoff_utc=kickoff)
    db.commit()

    payload = UserBetsCreateRequest(
        confirmation_id='abc-1',
        confirmed_at=datetime(2026, 3, 13, 11, 0, tzinfo=timezone.utc),
        items=[
            UserBetCreateItem(
                match_id=1,
                home_team='Home',
                away_team='Away',
                kickoff_utc=kickoff,
                market='MATCH_RESULT',
                selection='HOME',
                odds=2.5,
                fair_odds=2.2,
                ev_pct=8.0,
                edge_pct=5.0,
                confidence='HIGH',
                stake=1.5,
            )
        ],
    )

    response = create_user_bets(payload, db)
    row = db.execute(
        text('SELECT confirmation_id, settled, won, profit FROM user_bets WHERE confirmation_id = :confirmation_id'),
        {'confirmation_id': 'abc-1'},
    ).mappings().one()

    assert response.created_count == 1
    assert row['confirmation_id'] == 'abc-1'
    assert row['settled'] == 0
    assert row['won'] is None
    assert row['profit'] is None


def test_create_user_bets_rejects_matches_that_already_started() -> None:
    db = _setup_user_bets_sqlite_session()
    kickoff = datetime(2026, 3, 13, 11, 0, tzinfo=timezone.utc)
    _insert_match(db, match_id=1, kickoff_utc=kickoff)
    db.commit()

    payload = UserBetsCreateRequest(
        confirmation_id='abc-2',
        confirmed_at=datetime(2026, 3, 13, 12, 0, tzinfo=timezone.utc),
        items=[
            UserBetCreateItem(
                match_id=1,
                home_team='Home',
                away_team='Away',
                kickoff_utc=kickoff,
                market='MATCH_RESULT',
                selection='HOME',
                odds=2.5,
                fair_odds=2.2,
                ev_pct=8.0,
                edge_pct=5.0,
                confidence='HIGH',
                stake=1.5,
            )
        ],
    )

    with pytest.raises(HTTPException) as exc:
        create_user_bets(payload, db)

    assert exc.value.status_code == 422
    assert 'already started' in str(exc.value.detail)


def test_create_user_bets_accepts_extended_ou_market_rows() -> None:
    db = _setup_user_bets_sqlite_session()
    kickoff = datetime(2099, 3, 14, 12, 0, tzinfo=timezone.utc)
    _insert_match(db, match_id=1, kickoff_utc=kickoff)
    db.commit()

    payload = UserBetsCreateRequest(
        confirmation_id='abc-ou-45',
        confirmed_at=datetime(2026, 3, 13, 11, 0, tzinfo=timezone.utc),
        items=[
            UserBetCreateItem(
                match_id=1,
                home_team='Home',
                away_team='Away',
                kickoff_utc=kickoff,
                market='OU_4_5',
                selection='OVER',
                odds=4.9,
                fair_odds=4.2,
                ev_pct=16.7,
                edge_pct=6.6,
                confidence='MEDIUM',
                stake=0.1,
            )
        ],
    )

    response = create_user_bets(payload, db)

    assert response.created_count == 1
    saved = db.execute(
        text('SELECT market, selection FROM user_bets WHERE confirmation_id = :confirmation_id'),
        {'confirmation_id': 'abc-ou-45'},
    ).mappings().one()
    assert saved == {'market': 'OU_4_5', 'selection': 'OVER'}


def test_create_user_bets_returns_422_when_market_breaks_persistence_constraints() -> None:
    db = _setup_user_bets_sqlite_session()
    kickoff = datetime(2099, 3, 14, 12, 0, tzinfo=timezone.utc)
    _insert_match(db, match_id=1, kickoff_utc=kickoff)
    db.commit()

    payload = UserBetsCreateRequest(
        confirmation_id='abc-invalid-market',
        confirmed_at=datetime(2026, 3, 13, 11, 0, tzinfo=timezone.utc),
        items=[
            UserBetCreateItem(
                match_id=1,
                home_team='Home',
                away_team='Away',
                kickoff_utc=kickoff,
                market='OU_9_5',
                selection='OVER',
                odds=9.9,
                fair_odds=8.2,
                ev_pct=12.0,
                edge_pct=4.4,
                confidence='LOW',
                stake=0.1,
            )
        ],
    )

    with pytest.raises(HTTPException) as exc:
        create_user_bets(payload, db)

    assert exc.value.status_code == 422
    assert 'persistence constraints' in str(exc.value.detail)


def test_list_user_bets_filters_by_status_without_auto_settlement() -> None:
    db = _setup_user_bets_sqlite_session()
    kickoff = datetime(2026, 3, 14, 12, 0, tzinfo=timezone.utc)
    _insert_match(db, match_id=1, kickoff_utc=kickoff, status='FINISHED', home_goals=2, away_goals=1)
    _insert_match(db, match_id=2, kickoff_utc=kickoff, status='FINISHED', home_goals=0, away_goals=1)
    _insert_bet(db, confirmation_id='pending-1', match_id=1, market='MATCH_RESULT', selection='HOME', settled=False)
    _insert_bet(db, confirmation_id='settled-1', match_id=2, market='BTTS', selection='NO', settled=True, won=True, profit=2.25)
    db.commit()

    pending = list_user_bets(limit=50, offset=0, status='pending', db=db)
    settled = list_user_bets(limit=50, offset=0, status='settled', db=db)
    all_rows = list_user_bets(limit=50, offset=0, status='all', db=db)

    assert pending.total == 1
    assert pending.items[0].confirmation_id == 'pending-1'
    assert pending.items[0].settled is False
    assert settled.total == 1
    assert settled.items[0].confirmation_id == 'settled-1'
    assert settled.items[0].settled is True
    assert all_rows.total == 2


def test_user_bets_pnl_uses_persisted_state_only() -> None:
    db = _setup_user_bets_sqlite_session()
    kickoff = datetime(2026, 3, 14, 12, 0, tzinfo=timezone.utc)
    _insert_match(db, match_id=1, kickoff_utc=kickoff, status='FINISHED', home_goals=3, away_goals=1)
    _insert_bet(db, confirmation_id='pending-2', match_id=1, market='MATCH_RESULT', selection='HOME', settled=False)
    db.commit()

    response = user_bets_pnl(db)

    assert response.summary.total_bets == 1
    assert response.summary.pending_bets == 1
    assert response.summary.settled_bets == 0
    assert response.summary.total_profit == 0.0


def test_settle_pending_user_bets_settles_once_and_is_idempotent() -> None:
    db = _setup_user_bets_sqlite_session()
    kickoff = datetime(2026, 3, 14, 12, 0, tzinfo=timezone.utc)
    _insert_match(db, match_id=1, kickoff_utc=kickoff, status='FINISHED', home_goals=2, away_goals=1)
    _insert_bet(db, confirmation_id='settle-1', match_id=1, market='MATCH_RESULT', selection='HOME', settled=False)
    db.commit()

    first = settle_pending_user_bets(db)
    second = settle_pending_user_bets(db)
    row = db.execute(
        text('SELECT settled, won, home_goals, away_goals, profit, skip_reason FROM user_bets WHERE confirmation_id = :confirmation_id'),
        {'confirmation_id': 'settle-1'},
    ).mappings().one()

    assert first.settled_count == 1
    assert second.settled_count == 0
    assert row['settled'] == 1
    assert row['won'] == 1
    assert row['home_goals'] == 2
    assert row['away_goals'] == 1
    assert abs(row['profit'] - 2.25) < 1e-9
    assert row['skip_reason'] is None


def test_settle_pending_user_bets_records_skip_reasons_when_unsettlable() -> None:
    db = _setup_user_bets_sqlite_session()
    kickoff = datetime(2026, 3, 14, 12, 0, tzinfo=timezone.utc)
    _insert_match(db, match_id=1, kickoff_utc=kickoff, status='FINISHED', home_goals=None, away_goals=None)
    _insert_match(db, match_id=2, kickoff_utc=kickoff, status='FINISHED', home_goals=1, away_goals=0)
    _insert_bet(db, confirmation_id='skip-1', match_id=1, market='MATCH_RESULT', selection='HOME', settled=False)
    db.execute(text('PRAGMA ignore_check_constraints = ON'))
    try:
        _insert_bet(db, confirmation_id='skip-2', match_id=2, market='UNSUPPORTED', selection='HOME', settled=False)
    finally:
        db.execute(text('PRAGMA ignore_check_constraints = OFF'))
    db.commit()

    result = settle_pending_user_bets(db)
    rows = db.execute(
        text('SELECT confirmation_id, settled, skip_reason FROM user_bets ORDER BY confirmation_id')
    ).mappings().all()

    assert result.settled_count == 0
    assert result.skipped_by_reason == {
        'missing_final_score': 1,
        'unsupported_market_for_settlement': 1,
    }
    assert rows == [
        {'confirmation_id': 'skip-1', 'settled': 0, 'skip_reason': 'missing_final_score'},
        {'confirmation_id': 'skip-2', 'settled': 0, 'skip_reason': 'unsupported_market_for_settlement'},
    ]


def test_user_bets_reads_remain_public_over_http() -> None:
    db = _setup_user_bets_sqlite_session()
    kickoff = datetime(2026, 3, 14, 12, 0, tzinfo=timezone.utc)
    _insert_match(db, match_id=1, kickoff_utc=kickoff, status='FINISHED', home_goals=2, away_goals=1)
    _insert_bet(db, confirmation_id='public-1', match_id=1, market='MATCH_RESULT', selection='HOME', settled=True, won=True, profit=2.25)
    db.commit()

    app.dependency_overrides[get_db] = lambda: db
    try:
        client = TestClient(app, headers={'host': 'localhost'})
        list_response = client.get('/api/v1/user-bets')
        pnl_response = client.get('/api/v1/user-bets/pnl')
    finally:
        app.dependency_overrides.clear()

    assert list_response.status_code == 200
    assert list_response.json()['total'] == 1
    assert pnl_response.status_code == 200
    assert pnl_response.json()['summary']['total_bets'] == 1


def test_user_bets_writes_require_admin_authentication_over_http() -> None:
    db = _setup_user_bets_sqlite_session()
    kickoff = datetime(2099, 3, 14, 12, 0, tzinfo=timezone.utc)
    _insert_match(db, match_id=1, kickoff_utc=kickoff)
    db.commit()

    payload = {
        'confirmation_id': 'http-1',
        'confirmed_at': '2026-03-13T11:00:00Z',
        'items': [
            {
                'match_id': 1,
                'home_team': 'Home',
                'away_team': 'Away',
                'kickoff_utc': kickoff.isoformat(),
                'market': 'MATCH_RESULT',
                'selection': 'HOME',
                'odds': 2.5,
                'fair_odds': 2.2,
                'ev_pct': 8.0,
                'edge_pct': 5.0,
                'confidence': 'HIGH',
                'stake': 1.5,
            }
        ],
    }

    app.dependency_overrides[get_db] = lambda: db
    try:
        client = TestClient(app, headers={'host': 'localhost'})
        create_response = client.post('/api/v1/user-bets', json=payload)
        settle_response = client.post('/api/v1/user-bets/settle')
    finally:
        app.dependency_overrides.clear()

    assert create_response.status_code == 401
    assert settle_response.status_code == 401


def test_user_bets_writes_succeed_with_admin_override_over_http() -> None:
    db = _setup_user_bets_sqlite_session()
    kickoff = datetime(2099, 3, 14, 12, 0, tzinfo=timezone.utc)
    _insert_match(db, match_id=1, kickoff_utc=kickoff)
    db.commit()

    payload = {
        'confirmation_id': 'http-admin-1',
        'confirmed_at': '2026-03-13T11:00:00Z',
        'items': [
            {
                'match_id': 1,
                'home_team': 'Home',
                'away_team': 'Away',
                'kickoff_utc': kickoff.isoformat(),
                'market': 'MATCH_RESULT',
                'selection': 'HOME',
                'odds': 2.5,
                'fair_odds': 2.2,
                'ev_pct': 8.0,
                'edge_pct': 5.0,
                'confidence': 'HIGH',
                'stake': 1.5,
            }
        ],
    }

    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[verify_admin] = lambda: None
    try:
        client = TestClient(app, headers={'host': 'localhost'})
        response = client.post('/api/v1/user-bets', json=payload)
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json()['created_count'] == 1
