from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import Select, delete, distinct, func, select
from sqlalchemy.orm import Session

from app.models import SecurityEvent
from app.schemas import (
    SecurityEventIngestRequest,
    TrafficEventItem,
    TrafficEventsResponse,
    TrafficPurgeResponse,
    TrafficSummaryResponse,
    TrafficTopMetricItem,
)


@dataclass(slots=True)
class SecurityEventPurgeResult:
    retention_days: int
    matched_rows: int
    deleted_rows: int
    dry_run: bool


def _normalize_timestamp(value: datetime | None) -> datetime:
    if value is None:
        return datetime.now(timezone.utc)
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _normalize_text(value: str | None, *, max_length: int) -> str | None:
    if value is None:
        return None
    clean = value.strip()
    if not clean:
        return None
    return clean[:max_length]


def _normalize_meta(meta: dict[str, Any]) -> dict[str, Any]:
    clean: dict[str, Any] = {}
    for key, value in meta.items():
        if not isinstance(key, str):
            continue
        if value is None or isinstance(value, (str, int, float, bool)):
            clean[key] = value
    return clean


def record_security_event(db: Session, payload: SecurityEventIngestRequest) -> SecurityEvent:
    row = SecurityEvent(
        site_key=_normalize_text(payload.site_key, max_length=64) or 'apuesta',
        source=_normalize_text(payload.source, max_length=32) or 'unknown',
        event=_normalize_text(payload.event, max_length=128) or 'unknown',
        outcome=_normalize_text(payload.outcome, max_length=64) or 'unknown',
        method=_normalize_text(payload.method, max_length=16),
        path=_normalize_text(payload.path, max_length=512),
        client_ip=_normalize_text(payload.client_ip, max_length=128),
        user_agent=_normalize_text(payload.user_agent, max_length=255),
        email=_normalize_text(payload.email.lower() if payload.email else None, max_length=320),
        status_code=payload.status_code,
        perimeter_gate=bool(payload.perimeter_gate),
        meta=_normalize_meta(payload.meta),
        occurred_at=_normalize_timestamp(payload.timestamp),
    )
    db.add(row)
    db.flush()
    return row


def _build_events_query(*, site_key: str, window_hours: int) -> Select[tuple[SecurityEvent]]:
    cutoff = datetime.now(timezone.utc) - timedelta(hours=max(1, window_hours))
    return (
        select(SecurityEvent)
        .where(SecurityEvent.site_key == site_key, SecurityEvent.occurred_at >= cutoff)
        .order_by(SecurityEvent.occurred_at.desc(), SecurityEvent.id.desc())
    )


def _with_optional_filters(
    query: Select[tuple[SecurityEvent]],
    *,
    event: str | None,
    outcome: str | None,
    path_contains: str | None,
    client_ip: str | None,
) -> Select[tuple[SecurityEvent]]:
    if event:
        query = query.where(SecurityEvent.event == event)
    if outcome:
        query = query.where(SecurityEvent.outcome == outcome)
    if path_contains:
        query = query.where(SecurityEvent.path.ilike(f'%{path_contains}%'))
    if client_ip:
        query = query.where(SecurityEvent.client_ip.ilike(f'%{client_ip}%'))
    return query


def _top_metric(
    db: Session,
    *,
    site_key: str,
    window_hours: int,
    column,
    limit: int = 5,
) -> list[TrafficTopMetricItem]:
    cutoff = datetime.now(timezone.utc) - timedelta(hours=max(1, window_hours))
    rows = db.execute(
        select(column, func.count(SecurityEvent.id))
        .where(
            SecurityEvent.site_key == site_key,
            SecurityEvent.occurred_at >= cutoff,
            column.is_not(None),
        )
        .group_by(column)
        .order_by(func.count(SecurityEvent.id).desc(), column.asc())
        .limit(max(1, min(limit, 20)))
    ).all()
    return [
        TrafficTopMetricItem(value=str(value), count=int(count))
        for value, count in rows
        if value not in (None, '')
    ]


def build_traffic_summary(
    db: Session,
    *,
    site_key: str,
    window_hours: int,
) -> TrafficSummaryResponse:
    base_query = _build_events_query(site_key=site_key, window_hours=window_hours).subquery()
    total_events = int(db.scalar(select(func.count()).select_from(base_query)) or 0)
    unique_ips = int(
        db.scalar(
            select(func.count(distinct(base_query.c.client_ip))).where(base_query.c.client_ip.is_not(None))
        )
        or 0
    )
    denied_events = int(
        db.scalar(select(func.count()).select_from(base_query).where(base_query.c.outcome == 'denied')) or 0
    )
    rate_limited_events = int(
        db.scalar(select(func.count()).select_from(base_query).where(base_query.c.outcome == 'rate_limited')) or 0
    )
    return TrafficSummaryResponse(
        generated_at=datetime.now(timezone.utc),
        site_key=site_key,
        window_hours=max(1, window_hours),
        total_events=total_events,
        unique_ips=unique_ips,
        denied_events=denied_events,
        rate_limited_events=rate_limited_events,
        top_paths=_top_metric(db, site_key=site_key, window_hours=window_hours, column=SecurityEvent.path),
        top_ips=_top_metric(db, site_key=site_key, window_hours=window_hours, column=SecurityEvent.client_ip),
        top_events=_top_metric(db, site_key=site_key, window_hours=window_hours, column=SecurityEvent.event),
        top_outcomes=_top_metric(db, site_key=site_key, window_hours=window_hours, column=SecurityEvent.outcome),
    )


def list_traffic_events(
    db: Session,
    *,
    site_key: str,
    window_hours: int,
    event: str | None = None,
    outcome: str | None = None,
    path_contains: str | None = None,
    client_ip: str | None = None,
    limit: int = 100,
) -> TrafficEventsResponse:
    filtered_query = _with_optional_filters(
        _build_events_query(site_key=site_key, window_hours=window_hours),
        event=event,
        outcome=outcome,
        path_contains=path_contains,
        client_ip=client_ip,
    )
    subquery = filtered_query.subquery()
    total = int(db.scalar(select(func.count()).select_from(subquery)) or 0)
    rows = db.execute(filtered_query.limit(max(1, min(limit, 500)))).scalars().all()
    return TrafficEventsResponse(
        generated_at=datetime.now(timezone.utc),
        site_key=site_key,
        window_hours=max(1, window_hours),
        limit=max(1, min(limit, 500)),
        total=total,
        items=[
            TrafficEventItem(
                id=row.id,
                site_key=row.site_key,
                timestamp=row.occurred_at,
                source=row.source,
                event=row.event,
                outcome=row.outcome,
                method=row.method,
                path=row.path,
                client_ip=row.client_ip,
                user_agent=row.user_agent,
                email=row.email,
                status_code=row.status_code,
                perimeter_gate=row.perimeter_gate,
                meta=row.meta or {},
            )
            for row in rows
        ],
    )


def purge_security_events(
    db: Session,
    *,
    retention_days: int,
    dry_run: bool = False,
) -> SecurityEventPurgeResult:
    cutoff = datetime.now(timezone.utc) - timedelta(days=max(1, retention_days))
    matched_rows = int(
        db.scalar(
            select(func.count())
            .select_from(SecurityEvent)
            .where(SecurityEvent.occurred_at < cutoff)
        )
        or 0
    )
    deleted_rows = 0
    if not dry_run and matched_rows > 0:
        result = db.execute(delete(SecurityEvent).where(SecurityEvent.occurred_at < cutoff))
        deleted_rows = int(result.rowcount or 0)
    return SecurityEventPurgeResult(
        retention_days=max(1, retention_days),
        matched_rows=matched_rows,
        deleted_rows=deleted_rows,
        dry_run=bool(dry_run),
    )


def map_purge_result(result: SecurityEventPurgeResult) -> TrafficPurgeResponse:
    return TrafficPurgeResponse(
        retention_days=result.retention_days,
        matched_rows=result.matched_rows,
        deleted_rows=result.deleted_rows,
        dry_run=result.dry_run,
    )
