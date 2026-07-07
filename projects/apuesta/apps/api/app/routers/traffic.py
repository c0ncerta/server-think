from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.settings import get_settings
from app.database import get_db
from app.dependencies import verify_admin, verify_internal_service
from app.schemas import (
    SecurityEventIngestRequest,
    SecurityEventIngestResponse,
    TrafficEventsResponse,
    TrafficPurgeResponse,
    TrafficSummaryResponse,
)
from app.services.security_event_service import (
    build_traffic_summary,
    list_traffic_events,
    map_purge_result,
    purge_security_events,
    record_security_event,
)

settings = get_settings()

admin_router = APIRouter(
    prefix='/api/v1/admin/traffic',
    tags=['admin-traffic'],
    dependencies=[Depends(verify_admin)],
)

internal_router = APIRouter(
    prefix='/api/v1/internal',
    tags=['internal-traffic'],
    dependencies=[Depends(verify_internal_service)],
)


def _normalized_site(site_key: str | None) -> str:
    clean = (site_key or settings.SECURITY_EVENT_SITE_KEY).strip().lower()
    return clean or settings.SECURITY_EVENT_SITE_KEY


@internal_router.post('/security-events', response_model=SecurityEventIngestResponse, status_code=202)
def ingest_security_event(
    payload: SecurityEventIngestRequest,
    db: Session = Depends(get_db),
) -> SecurityEventIngestResponse:
    row = record_security_event(
        db,
        payload=payload.model_copy(update={'site_key': _normalized_site(payload.site_key)}),
    )
    db.commit()
    return SecurityEventIngestResponse(ok=True, id=row.id)


@admin_router.get('/summary', response_model=TrafficSummaryResponse)
@internal_router.get('/traffic/summary', response_model=TrafficSummaryResponse)
def traffic_summary(
    site_key: str | None = Query(default=None, min_length=1, max_length=64),
    window_hours: int = Query(default=24, ge=1, le=24 * 30),
    db: Session = Depends(get_db),
) -> TrafficSummaryResponse:
    return build_traffic_summary(db, site_key=_normalized_site(site_key), window_hours=window_hours)


@admin_router.get('/events', response_model=TrafficEventsResponse)
@internal_router.get('/traffic/events', response_model=TrafficEventsResponse)
def traffic_events(
    site_key: str | None = Query(default=None, min_length=1, max_length=64),
    window_hours: int = Query(default=24, ge=1, le=24 * 30),
    event: str | None = Query(default=None, min_length=1, max_length=128),
    outcome: str | None = Query(default=None, min_length=1, max_length=64),
    path_contains: str | None = Query(default=None, min_length=1, max_length=255),
    client_ip: str | None = Query(default=None, min_length=1, max_length=128),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
) -> TrafficEventsResponse:
    return list_traffic_events(
        db,
        site_key=_normalized_site(site_key),
        window_hours=window_hours,
        event=event,
        outcome=outcome,
        path_contains=path_contains,
        client_ip=client_ip,
        limit=limit,
    )


@admin_router.post('/purge', response_model=TrafficPurgeResponse)
@internal_router.post('/traffic/purge', response_model=TrafficPurgeResponse)
def traffic_purge(
    retention_days: int = Query(default=settings.SECURITY_EVENT_RETENTION_DAYS, ge=1, le=365),
    dry_run: bool = Query(default=False),
    db: Session = Depends(get_db),
) -> TrafficPurgeResponse:
    result = purge_security_events(db, retention_days=retention_days, dry_run=dry_run)
    if not dry_run:
        db.commit()
    return map_purge_result(result)
