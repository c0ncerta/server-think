from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.auth_rate_limiter import get_auth_rate_limiter
from app.core.security_audit import log_security_event
from app.core.settings import get_settings
from app.database import get_db
from app.schemas import (
    ApiErrorResponse,
    AuthCodeRequest,
    AuthCodeRequestResponse,
    AuthCodeVerifyRequest,
    AuthCodeVerifyResponse,
)
from app.services.admin_auth_service import request_admin_login_code, verify_admin_login_code

router = APIRouter(prefix='/api/v1/auth', tags=['auth'])

_AUTH_ERROR_RESPONSES = {
    401: {'model': ApiErrorResponse},
    422: {'model': ApiErrorResponse},
    429: {'model': ApiErrorResponse},
}


def _client_identifier(request: Request) -> str:
    client = request.client.host if request.client else ''
    return client or 'unknown'


def _enforce_auth_rate_limit(
    *,
    request: Request,
    email: str,
    route: str,
    max_attempts: int,
    window_seconds: int,
    lockout_seconds: int,
    event: str,
) -> None:
    normalized_email = email.strip().lower()
    limiter_key = f'{route}:{_client_identifier(request)}:{normalized_email}'
    decision = get_auth_rate_limiter().allow(
        key=limiter_key,
        max_attempts=max_attempts,
        window_seconds=window_seconds,
        lockout_seconds=lockout_seconds,
    )
    if decision.allowed:
        return
    log_security_event(
        event=event,
        outcome='rate_limited',
        request=request,
        email=normalized_email,
        reason='rate_limit_exceeded',
        retry_after_seconds=decision.retry_after_seconds,
    )
    raise HTTPException(
        status_code=429,
        detail='Too many authentication attempts. Try again later.',
        headers={'Retry-After': str(decision.retry_after_seconds)},
    )


@router.post(
    '/request-code',
    response_model=AuthCodeRequestResponse,
    status_code=status.HTTP_202_ACCEPTED,
    responses={422: {'model': ApiErrorResponse}, 429: {'model': ApiErrorResponse}},
)
def request_code(
    payload: AuthCodeRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> AuthCodeRequestResponse:
    settings = get_settings()
    _enforce_auth_rate_limit(
        request=request,
        email=payload.email,
        route='request-code',
        max_attempts=settings.AUTH_REQUEST_CODE_RATE_LIMIT_MAX_ATTEMPTS,
        window_seconds=settings.AUTH_REQUEST_CODE_RATE_LIMIT_WINDOW_SECONDS,
        lockout_seconds=settings.AUTH_REQUEST_CODE_LOCKOUT_SECONDS,
        event='admin_auth.request_code',
    )
    result = request_admin_login_code(db, settings, payload.email)
    log_security_event(
        event='admin_auth.request_code',
        outcome=result.status,
        request=request,
        email=result.email,
        reason=result.reason,
        retry_after_seconds=result.retry_after_seconds or None,
    )
    return AuthCodeRequestResponse(
        message='Si el correo esta autorizado, recibiras un codigo de acceso en unos segundos.'
    )


@router.post(
    '/verify-code',
    response_model=AuthCodeVerifyResponse,
    responses=_AUTH_ERROR_RESPONSES,
)
def verify_code(
    payload: AuthCodeVerifyRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> AuthCodeVerifyResponse:
    settings = get_settings()
    _enforce_auth_rate_limit(
        request=request,
        email=payload.email,
        route='verify-code',
        max_attempts=settings.AUTH_VERIFY_CODE_RATE_LIMIT_MAX_ATTEMPTS,
        window_seconds=settings.AUTH_VERIFY_CODE_RATE_LIMIT_WINDOW_SECONDS,
        lockout_seconds=settings.AUTH_VERIFY_CODE_LOCKOUT_SECONDS,
        event='admin_auth.verify_code',
    )
    result = verify_admin_login_code(db, settings, email=payload.email, code=payload.code)
    log_security_event(
        event='admin_auth.verify_code',
        outcome=result.status,
        request=request,
        email=result.email,
        reason=result.reason,
        failed_attempts=result.failed_attempts or None,
        max_attempts=result.max_attempts or None,
        invalidated=result.invalidated or None,
    )
    if result.identity is None:
        raise HTTPException(status_code=401, detail='Invalid login code.')
    return AuthCodeVerifyResponse(email=result.identity.email, role=result.identity.role)
