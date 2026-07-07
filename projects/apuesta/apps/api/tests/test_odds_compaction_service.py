from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.services.odds_compaction_service import compact_odds_snapshots


def _setup_sqlite_session() -> Session:
    engine = create_engine('sqlite+pysqlite:///:memory:', future=True)
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                CREATE TABLE odds_snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    match_id INTEGER NOT NULL,
                    bookmaker TEXT NOT NULL,
                    market_key TEXT NOT NULL,
                    selection TEXT NOT NULL,
                    line REAL NOT NULL,
                    odds_decimal REAL NOT NULL,
                    captured_at DATETIME NOT NULL,
                    source TEXT NOT NULL
                )
                """
            )
        )
    return Session(engine)


def _insert_snapshot(
    db: Session,
    *,
    match_id: int,
    bookmaker: str,
    market_key: str,
    selection: str,
    line: float,
    captured_at: datetime,
    source: str,
) -> None:
    db.execute(
        text(
            """
            INSERT INTO odds_snapshots
            (match_id, bookmaker, market_key, selection, line, odds_decimal, captured_at, source)
            VALUES
            (:match_id, :bookmaker, :market_key, :selection, :line, :odds_decimal, :captured_at, :source)
            """
        ),
        {
            'match_id': match_id,
            'bookmaker': bookmaker,
            'market_key': market_key,
            'selection': selection,
            'line': line,
            'odds_decimal': 2.0,
            'captured_at': captured_at,
            'source': source,
        },
    )


def test_compact_odds_snapshots_dry_run_does_not_delete() -> None:
    db = _setup_sqlite_session()
    now = datetime(2026, 3, 12, 12, 0, tzinfo=timezone.utc)
    old = now - timedelta(days=30)

    for offset in range(4):
        _insert_snapshot(
            db,
            match_id=1,
            bookmaker='stake',
            market_key='OU_2_5',
            selection='OVER',
            line=2.5,
            captured_at=old + timedelta(minutes=offset),
            source='odds-api.io',
        )
    db.commit()

    result = compact_odds_snapshots(
        db,
        retention_days=21,
        keep_per_key=2,
        dry_run=True,
        now_utc=now,
    )
    assert result.retention_days == 21
    assert result.keep_per_key == 2
    assert result.matched_rows == 2
    assert result.deleted_rows == 0

    remaining = int(db.execute(text('SELECT COUNT(*) FROM odds_snapshots')).scalar_one())
    assert remaining == 4


def test_compact_odds_snapshots_apply_keeps_two_per_key_and_source() -> None:
    db = _setup_sqlite_session()
    now = datetime(2026, 3, 12, 12, 0, tzinfo=timezone.utc)
    old = now - timedelta(days=40)

    # Same key/source => keep only 2 newest after compaction.
    for offset in range(5):
        _insert_snapshot(
            db,
            match_id=7,
            bookmaker='stake',
            market_key='OU_2_5',
            selection='OVER',
            line=2.5,
            captured_at=old + timedelta(minutes=offset),
            source='odds-api.io',
        )

    # Different source, same logical key => independently keeps 2.
    for offset in range(3):
        _insert_snapshot(
            db,
            match_id=7,
            bookmaker='stake',
            market_key='OU_2_5',
            selection='OVER',
            line=2.5,
            captured_at=old + timedelta(minutes=offset),
            source='oddspapi.com',
        )

    # Recent rows must remain untouched (outside retention scope).
    _insert_snapshot(
        db,
        match_id=7,
        bookmaker='stake',
        market_key='OU_2_5',
        selection='OVER',
        line=2.5,
        captured_at=now - timedelta(days=2),
        source='the-odds-api.com',
    )
    db.commit()

    result = compact_odds_snapshots(
        db,
        retention_days=21,
        keep_per_key=2,
        dry_run=False,
        now_utc=now,
    )
    db.commit()
    assert result.matched_rows == 4
    assert result.deleted_rows == 4

    kept_primary_old = int(
        db.execute(
            text(
                """
                SELECT COUNT(*) FROM odds_snapshots
                WHERE source = 'odds-api.io' AND captured_at < :cutoff
                """
            ),
            {'cutoff': now - timedelta(days=21)},
        ).scalar_one()
    )
    kept_secondary_old = int(
        db.execute(
            text(
                """
                SELECT COUNT(*) FROM odds_snapshots
                WHERE source = 'oddspapi.com' AND captured_at < :cutoff
                """
            ),
            {'cutoff': now - timedelta(days=21)},
        ).scalar_one()
    )
    recent_rows = int(
        db.execute(
            text(
                """
                SELECT COUNT(*) FROM odds_snapshots
                WHERE source = 'the-odds-api.com'
                """
            )
        ).scalar_one()
    )

    assert kept_primary_old == 2
    assert kept_secondary_old == 2
    assert recent_rows == 1


def test_compact_odds_snapshots_rejects_invalid_params() -> None:
    db = _setup_sqlite_session()
    try:
        compact_odds_snapshots(db, retention_days=0, keep_per_key=2)
        assert False, 'Expected ValueError for invalid retention_days'
    except ValueError as exc:
        assert 'retention_days must be >= 1' in str(exc)

    try:
        compact_odds_snapshots(db, retention_days=21, keep_per_key=0)
        assert False, 'Expected ValueError for invalid keep_per_key'
    except ValueError as exc:
        assert 'keep_per_key must be >= 1' in str(exc)
