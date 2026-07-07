from __future__ import annotations

from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, update
from sqlalchemy.orm import Session

from app.core.settings import Settings
from app.dependencies import verify_admin
from app.models import AdminAllowlistEntry, AdminLoginCode
from app.services.admin_auth_service import (
    AdminLoginCodeRequestResult,
    AdminLoginCodeVerifyResult,
    _deliver_login_code,
    list_admin_identities,
    normalize_admin_email,
    request_admin_login_code,
    resolve_admin_identity,
    upsert_admin_identity,
    verify_admin_login_code,
)


def _setup_admin_auth_session() -> Session:
    engine = create_engine('sqlite+pysqlite:///:memory:', future=True)
    AdminAllowlistEntry.__table__.create(bind=engine)
    AdminLoginCode.__table__.create(bind=engine)
    return Session(engine)


def test_normalize_admin_email_trims_and_lowercases() -> None:
    assert normalize_admin_email('  USER@Example.COM ') == 'user@example.com'


def test_list_admin_identities_merges_database_and_bootstrap() -> None:
    db = _setup_admin_auth_session()
    db.add(AdminAllowlistEntry(email='db@example.com', role='admin', active=True))
    db.commit()

    settings = Settings(ADMIN_BOOTSTRAP_EMAILS='boot@example.com')
    items = list_admin_identities(db, settings)

    assert [item.email for item in items] == ['boot@example.com', 'db@example.com']
    assert {item.source for item in items} == {'bootstrap', 'database'}


def test_request_and_verify_login_code_for_allowlisted_admin() -> None:
    db = _setup_admin_auth_session()
    settings = Settings(ADMIN_BOOTSTRAP_EMAILS='admin@example.com')
    with pytest.MonkeyPatch.context() as monkeypatch:
        monkeypatch.setattr('app.services.admin_auth_service._deliver_login_code', lambda *_args, **_kwargs: True)
        issued = request_admin_login_code(db, settings, 'admin@example.com')

    assert issued == AdminLoginCodeRequestResult(
        status='accepted',
        email='admin@example.com',
        reason='code_issued',
        retry_after_seconds=0,
    )

    row = db.query(AdminLoginCode).filter_by(email='admin@example.com').one()
    assert row.consumed_at is None

    db.execute(
        update(AdminLoginCode)
        .where(AdminLoginCode.id == row.id)
        .values(code_hash='8d969eef6ecad3c29a3a629280e686cf0c3f5d5a86aff3ca12020c923adc6c92')
    )
    db.commit()

    result = verify_admin_login_code(db, settings, email='admin@example.com', code='123456')

    assert result == AdminLoginCodeVerifyResult(
        status='verified',
        email='admin@example.com',
        reason='verified',
        identity=result.identity,
        failed_attempts=0,
        max_attempts=5,
        invalidated=False,
    )
    assert result.identity is not None
    assert result.identity.email == 'admin@example.com'
    consumed = db.get(AdminLoginCode, row.id)
    assert consumed is not None
    assert consumed.consumed_at is not None


def test_verify_login_code_rejects_non_allowlisted_email() -> None:
    db = _setup_admin_auth_session()
    settings = Settings()

    request_result = request_admin_login_code(db, settings, 'nope@example.com')

    assert db.query(AdminLoginCode).count() == 0
    assert request_result.status == 'ignored'
    verify_result = verify_admin_login_code(db, settings, email='nope@example.com', code='123456')
    assert verify_result.status == 'not_allowlisted'
    assert verify_result.identity is None


def test_request_login_code_does_not_persist_code_when_smtp_times_out(monkeypatch: pytest.MonkeyPatch) -> None:
    db = _setup_admin_auth_session()
    settings = Settings(
        ADMIN_BOOTSTRAP_EMAILS='admin@example.com',
        AUTH_EMAIL_FROM='Apuesta <login@example.com>',
        AUTH_SMTP_HOST='smtp.example.com',
        AUTH_SMTP_PORT=587,
        AUTH_SMTP_USERNAME='resend',
        AUTH_SMTP_PASSWORD='secret',
    )

    class BrokenSMTP:
        def __init__(self, *_args, **_kwargs) -> None:
            raise TimeoutError('timed out')

    monkeypatch.setattr('app.services.admin_auth_service.smtplib.SMTP', BrokenSMTP)

    result = request_admin_login_code(db, settings, 'admin@example.com')

    assert result.status == 'delivery_failed'
    assert db.query(AdminLoginCode).filter_by(email='admin@example.com').count() == 0


def test_request_login_code_does_not_persist_code_when_smtp_is_not_configured() -> None:
    db = _setup_admin_auth_session()
    settings = Settings(ADMIN_BOOTSTRAP_EMAILS='admin@example.com')

    result = request_admin_login_code(db, settings, 'admin@example.com')

    assert result.status == 'delivery_failed'
    assert db.query(AdminLoginCode).filter_by(email='admin@example.com').count() == 0


def test_deliver_login_code_adds_html_and_falls_back_to_smtp_username(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = Settings(
        AUTH_EMAIL_FROM='Apuesta',
        AUTH_SMTP_HOST='smtp.example.com',
        AUTH_SMTP_PORT=587,
        AUTH_SMTP_USERNAME='login@example.com',
        AUTH_SMTP_PASSWORD='secret',
    )
    sent_messages: list[object] = []

    class FakeSMTP:
        def __init__(self, *_args, **_kwargs) -> None:
            self.started_tls = False
            self.logged_in_with: tuple[str, str] | None = None

        def __enter__(self) -> 'FakeSMTP':
            return self

        def __exit__(self, exc_type, exc, tb) -> None:
            return None

        def starttls(self) -> None:
            self.started_tls = True

        def login(self, username: str, password: str) -> None:
            self.logged_in_with = (username, password)

        def send_message(self, message) -> None:
            sent_messages.append(message)

    monkeypatch.setattr('app.services.admin_auth_service.smtplib.SMTP', FakeSMTP)

    delivered = _deliver_login_code(settings, email='admin@example.com', code='246179')

    assert delivered is True
    assert len(sent_messages) == 1
    message = sent_messages[0]
    assert message['From'] == 'Apuesta Pro <login@example.com>'
    assert message['To'] == 'admin@example.com'
    assert message.is_multipart()

    plain_part, html_part = message.iter_parts()
    plain_body = plain_part.get_content()
    html_body = html_part.get_content()

    assert '246179' in plain_body
    assert 'Caduca en 15 minutos.' in plain_body
    assert '246179' in html_body
    assert 'Tu codigo de acceso' in html_body


def test_verify_login_code_invalidates_after_max_failed_attempts(monkeypatch: pytest.MonkeyPatch) -> None:
    db = _setup_admin_auth_session()
    settings = Settings(
        ADMIN_BOOTSTRAP_EMAILS='admin@example.com',
        ADMIN_LOGIN_CODE_MAX_VERIFY_ATTEMPTS=2,
    )
    monkeypatch.setattr('app.services.admin_auth_service._deliver_login_code', lambda *_args, **_kwargs: True)

    issue_result = request_admin_login_code(db, settings, 'admin@example.com')
    assert issue_result.status == 'accepted'

    first_result = verify_admin_login_code(db, settings, email='admin@example.com', code='000000')
    assert first_result.status == 'invalid'
    assert first_result.reason == 'invalid_code'
    first_attempt = db.query(AdminLoginCode).filter_by(email='admin@example.com').one()
    assert first_attempt.failed_attempts == 1
    assert first_attempt.invalidated_at is None

    second_result = verify_admin_login_code(db, settings, email='admin@example.com', code='111111')
    assert second_result.status == 'invalid'
    assert second_result.reason == 'max_attempts_reached'
    second_attempt = db.query(AdminLoginCode).filter_by(email='admin@example.com').one()
    assert second_attempt.failed_attempts == 2
    assert second_attempt.invalidated_at is not None

    third_result = verify_admin_login_code(db, settings, email='admin@example.com', code='111111')
    assert third_result.status == 'no_active_code'


def test_upsert_admin_identity_rejects_bootstrap_email() -> None:
    db = _setup_admin_auth_session()
    settings = Settings(ADMIN_BOOTSTRAP_EMAILS='owner@example.com')

    with pytest.raises(ValueError):
        upsert_admin_identity(db, settings, email='owner@example.com', role='admin', active=True)


def test_resolve_admin_identity_ignores_inactive_database_entry() -> None:
    db = _setup_admin_auth_session()
    db.add(AdminAllowlistEntry(email='inactive@example.com', role='admin', active=False))
    db.commit()

    settings = Settings()
    assert resolve_admin_identity(db, settings, 'inactive@example.com') is None


def test_verify_admin_accepts_signed_token(monkeypatch: pytest.MonkeyPatch) -> None:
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

    verify_admin(authorization=f'Bearer {token}')


def test_verify_admin_rejects_missing_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = Settings(ADMIN_AUTH_TOKEN_SECRET='secret-token')
    monkeypatch.setattr('app.dependencies.get_settings', lambda: settings)

    with pytest.raises(HTTPException) as exc:
        verify_admin()

    assert exc.value.status_code == 401
