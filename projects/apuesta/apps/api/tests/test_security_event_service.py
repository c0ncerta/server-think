from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.models import SecurityEvent
from app.schemas import SecurityEventIngestRequest
from app.services.security_event_service import (
    build_traffic_summary,
    list_traffic_events,
    purge_security_events,
    record_security_event,
)


def _setup_security_event_session() -> Session:
    engine = create_engine('sqlite+pysqlite:///:memory:', future=True)
    SecurityEvent.__table__.create(bind=engine)
    return Session(engine)


def test_record_and_list_security_events_for_site() -> None:
    db = _setup_security_event_session()

    record_security_event(
        db,
        SecurityEventIngestRequest(
            site_key='apuesta',
            source='web',
            event='admin_auth.verify_code',
            outcome='rate_limited',
            method='POST',
            path='/api/v1/auth/verify-code',
            client_ip='203.0.113.10',
            user_agent='Mozilla/5.0',
            email='admin@example.com',
        ),
    )
    record_security_event(
        db,
        SecurityEventIngestRequest(
            site_key='apuesta',
            source='api',
            event='admin_api.access',
            outcome='denied',
            method='GET',
            path='/api/v1/admin/traffic/summary',
            client_ip='203.0.113.10',
        ),
    )
    db.commit()

    summary = build_traffic_summary(db, site_key='apuesta', window_hours=24)
    events = list_traffic_events(db, site_key='apuesta', window_hours=24, limit=10)

    assert summary.total_events == 2
    assert summary.unique_ips == 1
    assert summary.denied_events == 1
    assert summary.rate_limited_events == 1
    assert summary.top_events[0].value == 'admin_api.access'
    assert events.total == 2
    assert {item.outcome for item in events.items} == {'denied', 'rate_limited'}


def test_purge_security_events_deletes_rows_older_than_retention() -> None:
    db = _setup_security_event_session()
    stale_row = SecurityEvent(
        site_key='apuesta',
        source='api',
        event='old.event',
        outcome='denied',
        occurred_at=datetime.now(timezone.utc) - timedelta(days=20),
    )
    fresh_row = SecurityEvent(
        site_key='apuesta',
        source='api',
        event='fresh.event',
        outcome='allowed',
        occurred_at=datetime.now(timezone.utc) - timedelta(days=1),
    )
    db.add_all([stale_row, fresh_row])
    db.commit()

    result = purge_security_events(db, retention_days=14, dry_run=False)
    db.commit()

    assert result.matched_rows == 1
    assert result.deleted_rows == 1
    remaining = db.query(SecurityEvent).all()
    assert [row.event for row in remaining] == ['fresh.event']
