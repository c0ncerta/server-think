from __future__ import annotations

from dataclasses import dataclass

import pytest
from fastapi.testclient import TestClient

from app.database import get_db
from app.main import app
from app.core.auth_rate_limiter import AuthRateLimiter


@dataclass(frozen=True)
class _RequestResult:
    status: str
    email: str
    reason: str
    retry_after_seconds: int = 0


@dataclass(frozen=True)
class _VerifyResult:
    status: str
    email: str
    reason: str
    identity: object | None = None
    failed_attempts: int = 0
    max_attempts: int = 0
    invalidated: bool = False


def test_request_code_rejects_invalid_email_shape() -> None:
    client = TestClient(app, headers={'host': 'localhost'})

    response = client.post('/api/v1/auth/request-code', json={'email': 'not-an-email'})

    assert response.status_code == 422
    body = response.json()
    assert body['detail'] == 'Request validation failed.'
    assert body['error']['details'][0]['loc'] == ['body', 'email']


def test_request_code_normalizes_email_before_service_call(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: list[str] = []

    def _fake_request_code(_db, _settings, email: str) -> _RequestResult:
        captured.append(email)
        return _RequestResult(status='accepted', email=email, reason='code_issued')

    app.dependency_overrides[get_db] = lambda: object()
    monkeypatch.setattr('app.routers.auth.request_admin_login_code', _fake_request_code)
    try:
        client = TestClient(app, headers={'host': 'localhost'})
        response = client.post('/api/v1/auth/request-code', json={'email': ' Admin@Example.com '})
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 202
    assert captured == ['admin@example.com']


def test_request_code_rate_limit_ignores_spoofed_forwarded_for(monkeypatch: pytest.MonkeyPatch) -> None:
    limiter = AuthRateLimiter(redis_url='', socket_timeout_seconds=0.1)

    def _fake_request_code(_db, _settings, email: str) -> _RequestResult:
        return _RequestResult(status='accepted', email=email, reason='code_issued')

    app.dependency_overrides[get_db] = lambda: object()
    monkeypatch.setattr('app.routers.auth.get_auth_rate_limiter', lambda: limiter)
    monkeypatch.setattr('app.routers.auth.request_admin_login_code', _fake_request_code)
    monkeypatch.setattr(
        'app.routers.auth.get_settings',
        lambda: type(
            'SettingsStub',
            (),
            {
                'AUTH_REQUEST_CODE_RATE_LIMIT_MAX_ATTEMPTS': 1,
                'AUTH_REQUEST_CODE_RATE_LIMIT_WINDOW_SECONDS': 300,
                'AUTH_REQUEST_CODE_LOCKOUT_SECONDS': 600,
                'AUTH_VERIFY_CODE_RATE_LIMIT_MAX_ATTEMPTS': 1,
                'AUTH_VERIFY_CODE_RATE_LIMIT_WINDOW_SECONDS': 300,
                'AUTH_VERIFY_CODE_LOCKOUT_SECONDS': 600,
            },
        )(),
    )
    try:
        client = TestClient(app, headers={'host': 'localhost'})
        first = client.post(
            '/api/v1/auth/request-code',
            json={'email': 'admin@example.com'},
            headers={'x-forwarded-for': '198.51.100.10'},
        )
        second = client.post(
            '/api/v1/auth/request-code',
            json={'email': 'admin@example.com'},
            headers={'x-forwarded-for': '203.0.113.77'},
        )
    finally:
        app.dependency_overrides.clear()

    assert first.status_code == 202
    assert second.status_code == 429


def test_verify_code_rate_limit_ignores_spoofed_forwarded_for(monkeypatch: pytest.MonkeyPatch) -> None:
    limiter = AuthRateLimiter(redis_url='', socket_timeout_seconds=0.1)

    def _fake_verify_code(_db, _settings, *, email: str, code: str) -> _VerifyResult:
        return _VerifyResult(status='invalid', email=email, reason='invalid_code')

    app.dependency_overrides[get_db] = lambda: object()
    monkeypatch.setattr('app.routers.auth.get_auth_rate_limiter', lambda: limiter)
    monkeypatch.setattr('app.routers.auth.verify_admin_login_code', _fake_verify_code)
    monkeypatch.setattr(
        'app.routers.auth.get_settings',
        lambda: type(
            'SettingsStub',
            (),
            {
                'AUTH_REQUEST_CODE_RATE_LIMIT_MAX_ATTEMPTS': 1,
                'AUTH_REQUEST_CODE_RATE_LIMIT_WINDOW_SECONDS': 300,
                'AUTH_REQUEST_CODE_LOCKOUT_SECONDS': 600,
                'AUTH_VERIFY_CODE_RATE_LIMIT_MAX_ATTEMPTS': 1,
                'AUTH_VERIFY_CODE_RATE_LIMIT_WINDOW_SECONDS': 300,
                'AUTH_VERIFY_CODE_LOCKOUT_SECONDS': 600,
            },
        )(),
    )
    try:
        client = TestClient(app, headers={'host': 'localhost'})
        first = client.post(
            '/api/v1/auth/verify-code',
            json={'email': 'admin@example.com', 'code': '123456'},
            headers={'x-forwarded-for': '198.51.100.10'},
        )
        second = client.post(
            '/api/v1/auth/verify-code',
            json={'email': 'admin@example.com', 'code': '123456'},
            headers={'x-forwarded-for': '203.0.113.77'},
        )
    finally:
        app.dependency_overrides.clear()

    assert first.status_code == 401
    assert second.status_code == 429
