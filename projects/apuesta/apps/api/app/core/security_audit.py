from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any

from fastapi import Request

from app.core.settings import get_settings
from app.database import SessionLocal
from app.schemas import SecurityEventIngestRequest
from app.services.security_event_service import record_security_event

logger = logging.getLogger('security.audit')
settings = get_settings()


def client_ip_from_request(request: Request | None) -> str | None:
    if request is None:
        return None
    forwarded_for = request.headers.get('x-forwarded-for', '')
    if forwarded_for:
        return forwarded_for.split(',')[0].strip() or None
    real_ip = request.headers.get('x-real-ip', '').strip()
    if real_ip:
        return real_ip
    client = request.client.host if request.client else ''
    return client or None


def user_agent_from_request(request: Request | None, *, max_length: int = 160) -> str | None:
    if request is None:
        return None
    user_agent = request.headers.get('user-agent', '').strip()
    if not user_agent:
        return None
    if len(user_agent) <= max_length:
        return user_agent
    return f'{user_agent[: max_length - 3]}...'


def perimeter_gate_active(request: Request | None) -> bool:
    if request is None:
        return False
    return bool(request.headers.get('x-admin-gate', '').strip())


def log_security_event(
    *,
    event: str,
    outcome: str,
    request: Request | None = None,
    email: str | None = None,
    reason: str | None = None,
    **extra: Any,
) -> None:
    payload: dict[str, Any] = {
        'timestamp': datetime.now(timezone.utc).isoformat(),
        'site_key': settings.SECURITY_EVENT_SITE_KEY,
        'source': 'api',
        'event': event,
        'outcome': outcome,
        'perimeter_gate': perimeter_gate_active(request),
    }
    if request is not None:
        payload['method'] = request.method
        payload['path'] = request.url.path
    client_ip = client_ip_from_request(request)
    if client_ip:
        payload['client_ip'] = client_ip
    user_agent = user_agent_from_request(request)
    if user_agent:
        payload['user_agent'] = user_agent
    if email:
        payload['email'] = email.strip().lower()
    if reason:
        payload['reason'] = reason
    for key, value in extra.items():
        if value is not None:
            payload[key] = value

    logger.info(json.dumps(payload, ensure_ascii=True, separators=(',', ':'), sort_keys=True))
    try:
        ingest_payload = SecurityEventIngestRequest(
            site_key=str(payload.get('site_key') or settings.SECURITY_EVENT_SITE_KEY),
            source=str(payload.get('source') or 'api'),
            event=str(payload['event']),
            outcome=str(payload['outcome']),
            timestamp=datetime.fromisoformat(str(payload['timestamp'])),
            method=payload.get('method'),
            path=payload.get('path'),
            client_ip=payload.get('client_ip'),
            user_agent=payload.get('user_agent'),
            email=payload.get('email'),
            status_code=payload.get('status_code'),
            perimeter_gate=bool(payload.get('perimeter_gate', False)),
            meta={
                key: value
                for key, value in payload.items()
                if key
                not in {
                    'timestamp',
                    'site_key',
                    'source',
                    'event',
                    'outcome',
                    'method',
                    'path',
                    'client_ip',
                    'user_agent',
                    'email',
                    'status_code',
                    'perimeter_gate',
                }
            },
        )
        with SessionLocal() as db:
            record_security_event(db, ingest_payload)
            db.commit()
    except Exception:
        logger.exception('security.audit.persist_failed')
