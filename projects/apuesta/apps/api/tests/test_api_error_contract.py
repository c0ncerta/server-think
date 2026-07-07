from __future__ import annotations

from datetime import datetime, timedelta, timezone

import httpx
import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.settings import Settings
from app.database import get_db
from app.dependencies import get_ingest_service
from app.main import app
from app.models import AdminAllowlistEntry, AdminLoginCode
from app.services.refresh_job_service import RefreshJobConflictError


def _setup_auth_session() -> Session:
    engine = create_engine('sqlite+pysqlite:///:memory:', future=True)
    AdminAllowlistEntry.__table__.create(bind=engine)
    AdminLoginCode.__table__.create(bind=engine)
    return Session(engine)


def _admin_headers(monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    settings = Settings(ADMIN_AUTH_TOKEN_SECRET='secret-token')
    token = jwt.encode(
        {
            'sub': 'admin@example.com',
            'email': 'admin@example.com',
            'role': 'admin',
            'type': 'admin_access',
            'iss': 'apuesta-web',
            'iat': int(datetime.now(timezone.utc).timestamp()),
            'exp': int((datetime.now(timezone.utc) + timedelta(minutes=5)).timestamp()),
        },
        settings.ADMIN_AUTH_TOKEN_SECRET,
        algorithm='HS256',
    )
    monkeypatch.setattr('app.dependencies.get_settings', lambda: settings)
    return {
        'authorization': f'Bearer {token}',
        'host': 'localhost',
    }


def _error_schema_ref(operation: dict, status_code: int) -> str:
    return operation['responses'][str(status_code)]['content']['application/json']['schema']['$ref']


def test_admin_routes_return_normalized_unauthorized_error() -> None:
    client = TestClient(app, headers={'host': 'localhost'})

    response = client.get('/api/v1/admin/evaluation-reports')

    assert response.status_code == 401
    assert response.json() == {
        'detail': 'Admin authentication required.',
        'error': {
            'code': 'UNAUTHORIZED',
            'message': 'Admin authentication required.',
            'details': [],
        },
    }


def test_auth_validation_errors_use_normalized_shape() -> None:
    db = _setup_auth_session()
    app.dependency_overrides[get_db] = lambda: db
    try:
        client = TestClient(app, headers={'host': 'localhost'})
        response = client.post('/api/v1/auth/request-code', json={'email': ''})
    finally:
        app.dependency_overrides.clear()
        db.close()

    body = response.json()
    assert response.status_code == 422
    assert body['detail'] == 'Request validation failed.'
    assert body['error']['code'] == 'VALIDATION_ERROR'
    assert body['error']['message'] == 'Request validation failed.'
    assert body['error']['details']
    assert body['error']['details'][0]['loc'] == ['body', 'email']


def test_unknown_routes_return_normalized_not_found_error() -> None:
    client = TestClient(app, headers={'host': 'localhost'})

    response = client.get('/api/v1/does-not-exist')

    assert response.status_code == 404
    assert response.json() == {
        'detail': 'Resource not found.',
        'error': {
            'code': 'NOT_FOUND',
            'message': 'Resource not found.',
            'details': [],
        },
    }


def test_admin_openapi_documents_error_contracts() -> None:
    client = TestClient(app, headers={'host': 'localhost'})

    response = client.get('/openapi.json')
    assert response.status_code == 200

    paths = response.json()['paths']
    assert _error_schema_ref(paths['/api/v1/admin/access-allowlist']['get'], 401) == '#/components/schemas/ApiErrorResponse'
    assert _error_schema_ref(paths['/api/v1/admin/access-allowlist']['post'], 400) == '#/components/schemas/ApiErrorResponse'
    assert _error_schema_ref(paths['/api/v1/admin/ingest-diagnostics-catalog']['get'], 400) == '#/components/schemas/ApiErrorResponse'
    assert _error_schema_ref(paths['/api/v1/admin/evaluation-reports/purge']['post'], 400) == '#/components/schemas/ApiErrorResponse'
    assert _error_schema_ref(paths['/api/v1/admin/evaluation-reports/{report_id}']['get'], 404) == '#/components/schemas/ApiErrorResponse'
    assert _error_schema_ref(paths['/api/v1/admin/ingest-diagnostics-runs/{run_id}']['get'], 404) == '#/components/schemas/ApiErrorResponse'
    assert _error_schema_ref(paths['/api/v1/admin/odds-mapping-debug']['get'], 502) == '#/components/schemas/ApiErrorResponse'
    assert _error_schema_ref(paths['/api/v1/admin/scheduler-status']['get'], 503) == '#/components/schemas/ApiErrorResponse'


def test_admin_refresh_job_conflict_uses_normalized_shape(monkeypatch: pytest.MonkeyPatch) -> None:
    headers = _admin_headers(monkeypatch)

    class ConflictRunner:
        def enqueue(self, _payload):
            raise RefreshJobConflictError(active_job_id=42, active_status='running')

    app.state.refresh_job_runner = ConflictRunner()
    client = TestClient(app, headers=headers)
    response = client.post(
        '/api/v1/admin/refresh-jobs',
        json={
            'competitions': ['PD'],
            'season': 2025,
            'markets': ['OU_2_5'],
            'refresh_matches': True,
            'refresh_xg': True,
            'refresh_odds': True,
            'persist_diagnostics': False,
        },
    )

    body = response.json()
    assert response.status_code == 409
    assert body['detail'] == 'Another refresh job is already running.'
    assert body['error']['code'] == 'CONFLICT'
    assert body['error']['message'] == 'Another refresh job is already running.'
    assert body['error']['details'][0]['active_job_id'] == 42
    assert body['error']['details'][0]['active_status'] == 'running'


def test_admin_sync_refresh_returns_gone_when_disabled(monkeypatch: pytest.MonkeyPatch) -> None:
    headers = _admin_headers(monkeypatch)
    monkeypatch.setattr('app.routers.admin.settings.ADMIN_SYNC_REFRESH_ENABLED', False)

    client = TestClient(app, headers=headers)
    response = client.post(
        '/api/v1/admin/refresh',
        json={
            'competitions': ['PD'],
            'season': 2025,
            'markets': ['OU_2_5'],
            'refresh_matches': True,
            'refresh_xg': True,
            'refresh_odds': True,
            'persist_diagnostics': False,
        },
    )

    body = response.json()
    assert response.status_code == 410
    assert body['detail'] == 'Synchronous refresh has been retired. Use /api/v1/admin/refresh-jobs instead.'
    assert body['error']['code'] == 'GONE'
    assert body['error']['message'] == body['detail']


def test_admin_allowlist_bad_request_uses_normalized_shape(monkeypatch: pytest.MonkeyPatch) -> None:
    headers = _admin_headers(monkeypatch)
    app.dependency_overrides[get_db] = lambda: object()
    monkeypatch.setattr(
        'app.routers.admin.upsert_admin_allowlist_entry',
        lambda *_args, **_kwargs: (_ for _ in ()).throw(ValueError('Bootstrap emails must stay managed in env.')),
    )
    try:
        client = TestClient(app, headers=headers)
        response = client.post(
            '/api/v1/admin/access-allowlist',
            json={'email': 'owner@example.com', 'role': 'admin', 'active': True},
        )
    finally:
        app.dependency_overrides.clear()

    body = response.json()
    assert response.status_code == 400
    assert body['detail'] == 'Bootstrap emails must stay managed in env.'
    assert body['error']['code'] == 'BAD_REQUEST'
    assert body['error']['message'] == 'Bootstrap emails must stay managed in env.'


def test_admin_evaluation_report_not_found_uses_normalized_shape(monkeypatch: pytest.MonkeyPatch) -> None:
    headers = _admin_headers(monkeypatch)

    class MissingReportDb:
        def get(self, *_args, **_kwargs):
            return None

    app.dependency_overrides[get_db] = lambda: MissingReportDb()
    try:
        client = TestClient(app, headers=headers)
        response = client.get('/api/v1/admin/evaluation-reports/999')
    finally:
        app.dependency_overrides.clear()

    body = response.json()
    assert response.status_code == 404
    assert body['detail'] == 'Evaluation report not found.'
    assert body['error']['code'] == 'NOT_FOUND'
    assert body['error']['message'] == 'Evaluation report not found.'


def test_admin_evaluation_reports_purge_bad_request_uses_normalized_shape(monkeypatch: pytest.MonkeyPatch) -> None:
    headers = _admin_headers(monkeypatch)
    app.dependency_overrides[get_db] = lambda: object()
    monkeypatch.setattr(
        'app.routers.admin.purge_evaluation_reports',
        lambda *_args, **_kwargs: (_ for _ in ()).throw(ValueError('retention_days must be >= 1, got 0')),
    )
    try:
        client = TestClient(app, headers=headers)
        response = client.post('/api/v1/admin/evaluation-reports/purge?retention_days=1&dry_run=true')
    finally:
        app.dependency_overrides.clear()

    body = response.json()
    assert response.status_code == 400
    assert body['detail'] == 'retention_days must be >= 1, got 0'
    assert body['error']['code'] == 'BAD_REQUEST'
    assert body['error']['message'] == 'retention_days must be >= 1, got 0'


def test_admin_ingest_diagnostics_catalog_invalid_version_uses_normalized_shape(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    headers = _admin_headers(monkeypatch)

    client = TestClient(app, headers=headers)
    response = client.get('/api/v1/admin/ingest-diagnostics-catalog?diagnostics_version=v2')

    body = response.json()
    assert response.status_code == 400
    assert body['detail'] == 'Unsupported diagnostics catalog version: v2'
    assert body['error']['code'] == 'BAD_REQUEST'
    assert body['error']['message'] == 'Unsupported diagnostics catalog version: v2'


def test_admin_ingest_diagnostics_run_not_found_uses_normalized_shape(monkeypatch: pytest.MonkeyPatch) -> None:
    headers = _admin_headers(monkeypatch)

    class MissingDiagnosticsDb:
        def get(self, *_args, **_kwargs):
            return None

    app.dependency_overrides[get_db] = lambda: MissingDiagnosticsDb()
    try:
        client = TestClient(app, headers=headers)
        response = client.get('/api/v1/admin/ingest-diagnostics-runs/999')
    finally:
        app.dependency_overrides.clear()

    body = response.json()
    assert response.status_code == 404
    assert body['detail'] == 'Ingest diagnostics run not found.'
    assert body['error']['code'] == 'NOT_FOUND'
    assert body['error']['message'] == 'Ingest diagnostics run not found.'


def test_admin_odds_mapping_provider_errors_use_normalized_shape(monkeypatch: pytest.MonkeyPatch) -> None:
    headers = _admin_headers(monkeypatch)

    class BrokenOddsProvider:
        def fetch_events(self, **_kwargs):
            raise httpx.RequestError('boom', request=httpx.Request('GET', 'https://example.test/events'))

    class DummyIngestService:
        _odds_provider = BrokenOddsProvider()

    app.dependency_overrides[get_db] = lambda: object()
    app.dependency_overrides[get_ingest_service] = lambda: DummyIngestService()
    try:
        client = TestClient(app, headers=headers)
        response = client.get('/api/v1/admin/odds-mapping-debug')
    finally:
        app.dependency_overrides.clear()

    body = response.json()
    assert response.status_code == 502
    assert body['detail'] == 'Odds provider request error: RequestError.'
    assert body['error']['code'] == 'REQUEST_ERROR'
    assert body['error']['message'] == 'Odds provider request error: RequestError.'


def test_admin_scheduler_unavailable_uses_normalized_shape(monkeypatch: pytest.MonkeyPatch) -> None:
    headers = _admin_headers(monkeypatch)

    app.state.scheduler = None
    client = TestClient(app, headers=headers)
    response = client.get('/api/v1/admin/scheduler-status')

    body = response.json()
    assert response.status_code == 503
    assert body['detail'] == 'Scheduler not initialised.'
    assert body['error']['code'] == 'SERVICE_UNAVAILABLE'
    assert body['error']['message'] == 'Scheduler not initialised.'


@pytest.mark.parametrize('method,path', [
    ('post', '/api/v1/admin/scheduler/start'),
    ('post', '/api/v1/admin/scheduler/stop'),
])
def test_admin_scheduler_mutation_endpoints_use_normalized_unavailable_shape(
    monkeypatch: pytest.MonkeyPatch,
    method: str,
    path: str,
) -> None:
    headers = _admin_headers(monkeypatch)

    app.state.scheduler = None
    client = TestClient(app, headers=headers)
    response = getattr(client, method)(path)

    body = response.json()
    assert response.status_code == 503
    assert body['detail'] == 'Scheduler not initialised.'
    assert body['error']['code'] == 'SERVICE_UNAVAILABLE'
    assert body['error']['message'] == 'Scheduler not initialised.'
