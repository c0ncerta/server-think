from __future__ import annotations

import hashlib
import html
import logging
import secrets
import smtplib
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from email.utils import formataddr, parseaddr
from math import ceil
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.settings import Settings
from app.models import AdminAllowlistEntry, AdminLoginCode
from app.schemas import AdminAllowlistItem, AdminAllowlistResponse

logger = logging.getLogger(__name__)
DEFAULT_AUTH_EMAIL_NAME = 'Apuesta Pro'


@dataclass(frozen=True)
class AdminIdentity:
    email: str
    role: str
    source: str
    created_at: datetime | None
    id: int | None = None


@dataclass(frozen=True)
class AdminLoginCodeRequestResult:
    status: Literal['accepted', 'ignored', 'cooldown', 'delivery_failed']
    email: str
    reason: str
    retry_after_seconds: int = 0


@dataclass(frozen=True)
class AdminLoginCodeVerifyResult:
    status: Literal['verified', 'invalid', 'not_allowlisted', 'no_active_code']
    email: str
    reason: str
    identity: AdminIdentity | None = None
    failed_attempts: int = 0
    max_attempts: int = 0
    invalidated: bool = False


def normalize_admin_email(value: str) -> str:
    return value.strip().lower()


def bootstrap_admin_emails(settings: Settings) -> set[str]:
    return {
        normalize_admin_email(item)
        for item in settings.ADMIN_BOOTSTRAP_EMAILS.split(',')
        if item.strip()
    }


def list_admin_identities(db: Session, settings: Settings) -> list[AdminIdentity]:
    rows = db.scalars(select(AdminAllowlistEntry).order_by(AdminAllowlistEntry.email.asc())).all()
    items = [
        AdminIdentity(
            id=row.id,
            email=row.email,
            role=row.role,
            source='database',
            created_at=row.created_at,
        )
        for row in rows
    ]
    seen = {item.email for item in items}
    for email in sorted(bootstrap_admin_emails(settings)):
        if email in seen:
            continue
        items.append(
            AdminIdentity(
                id=None,
                email=email,
                role='admin',
                source='bootstrap',
                created_at=None,
            )
        )
    return sorted(items, key=lambda item: item.email)


def map_admin_allowlist_item(identity: AdminIdentity, *, active: bool = True) -> AdminAllowlistItem:
    return AdminAllowlistItem(
        id=identity.id,
        email=identity.email,
        role=identity.role,
        active=active,
        source=identity.source,
        created_at=identity.created_at,
    )


def list_admin_allowlist(db: Session, settings: Settings) -> AdminAllowlistResponse:
    identities = list_admin_identities(db, settings)
    return AdminAllowlistResponse(
        items=[map_admin_allowlist_item(identity) for identity in identities]
    )


def resolve_admin_identity(db: Session, settings: Settings, email: str) -> AdminIdentity | None:
    normalized = normalize_admin_email(email)
    row = db.scalar(select(AdminAllowlistEntry).where(AdminAllowlistEntry.email == normalized).limit(1))
    if row is not None:
        if not row.active:
            return None
        return AdminIdentity(
            id=row.id,
            email=row.email,
            role=row.role,
            source='database',
            created_at=row.created_at,
        )
    if normalized in bootstrap_admin_emails(settings):
        return AdminIdentity(
            id=None,
            email=normalized,
            role='admin',
            source='bootstrap',
            created_at=None,
        )
    return None


def upsert_admin_identity(
    db: Session,
    settings: Settings,
    *,
    email: str,
    role: str,
    active: bool,
) -> AdminIdentity:
    normalized = normalize_admin_email(email)
    if normalized in bootstrap_admin_emails(settings):
        raise ValueError('Bootstrap admins are managed through environment configuration.')

    row = db.scalar(select(AdminAllowlistEntry).where(AdminAllowlistEntry.email == normalized).limit(1))
    if row is None:
        row = AdminAllowlistEntry(email=normalized, role=role, active=active)
        db.add(row)
    else:
        row.role = role
        row.active = active
    db.commit()
    db.refresh(row)
    return AdminIdentity(
        id=row.id,
        email=row.email,
        role=row.role,
        source='database',
        created_at=row.created_at,
    )


def upsert_admin_allowlist_entry(
    db: Session,
    settings: Settings,
    *,
    email: str,
    role: str,
    active: bool,
) -> AdminAllowlistItem:
    identity = upsert_admin_identity(
        db,
        settings,
        email=email,
        role=role,
        active=active,
    )
    return map_admin_allowlist_item(identity, active=active)


def request_admin_login_code(db: Session, settings: Settings, email: str) -> AdminLoginCodeRequestResult:
    normalized_email = normalize_admin_email(email)
    identity = resolve_admin_identity(db, settings, email)
    if identity is None:
        logger.info('Ignoring login code request for non-allowlisted email=%s', normalized_email)
        return AdminLoginCodeRequestResult(
            status='ignored',
            email=normalized_email,
            reason='not_allowlisted',
        )

    normalized = identity.email
    now = datetime.now(timezone.utc)
    resend_cutoff = now - timedelta(seconds=max(0, settings.ADMIN_LOGIN_CODE_RESEND_SECONDS))
    recent = db.scalar(
        select(AdminLoginCode)
        .where(
            AdminLoginCode.email == normalized,
            AdminLoginCode.created_at >= resend_cutoff,
        )
        .order_by(AdminLoginCode.created_at.desc())
        .limit(1)
    )
    if recent is not None:
        logger.info('Skipping login code resend for email=%s within cooldown window.', normalized)
        available_at = recent.created_at + timedelta(seconds=max(0, settings.ADMIN_LOGIN_CODE_RESEND_SECONDS))
        retry_after_seconds = max(1, ceil((available_at - now).total_seconds()))
        return AdminLoginCodeRequestResult(
            status='cooldown',
            email=normalized,
            reason='resend_cooldown',
            retry_after_seconds=retry_after_seconds,
        )

    code = f'{secrets.randbelow(1_000_000):06d}'
    if not _deliver_login_code(settings, email=normalized, code=code):
        logger.warning('Admin login code delivery skipped for email=%s.', normalized)
        return AdminLoginCodeRequestResult(
            status='delivery_failed',
            email=normalized,
            reason='delivery_failed',
        )

    db.query(AdminLoginCode).filter(
        AdminLoginCode.email == normalized,
        AdminLoginCode.consumed_at.is_(None),
        AdminLoginCode.invalidated_at.is_(None),
        AdminLoginCode.expires_at >= now,
    ).update(
        {AdminLoginCode.invalidated_at: now},
        synchronize_session=False,
    )
    row = AdminLoginCode(
        email=normalized,
        code_hash=_hash_login_code(code),
        failed_attempts=0,
        expires_at=now + timedelta(minutes=max(1, settings.ADMIN_LOGIN_CODE_TTL_MINUTES)),
    )
    db.add(row)
    db.commit()
    return AdminLoginCodeRequestResult(
        status='accepted',
        email=normalized,
        reason='code_issued',
    )


def verify_admin_login_code(
    db: Session,
    settings: Settings,
    *,
    email: str,
    code: str,
) -> AdminLoginCodeVerifyResult:
    normalized_email = normalize_admin_email(email)
    identity = resolve_admin_identity(db, settings, email)
    if identity is None:
        return AdminLoginCodeVerifyResult(
            status='not_allowlisted',
            email=normalized_email,
            reason='not_allowlisted',
        )

    normalized = identity.email
    now = datetime.now(timezone.utc)
    row = db.scalar(
        select(AdminLoginCode)
        .where(
            AdminLoginCode.email == normalized,
            AdminLoginCode.expires_at >= now,
            AdminLoginCode.consumed_at.is_(None),
            AdminLoginCode.invalidated_at.is_(None),
        )
        .order_by(AdminLoginCode.created_at.desc())
        .limit(1)
    )
    if row is None:
        return AdminLoginCodeVerifyResult(
            status='no_active_code',
            email=normalized,
            reason='no_active_code',
            max_attempts=max(1, settings.ADMIN_LOGIN_CODE_MAX_VERIFY_ATTEMPTS),
        )

    expected_hash = _hash_login_code(code)
    if secrets.compare_digest(row.code_hash, expected_hash):
        row.consumed_at = now
        db.commit()
        return AdminLoginCodeVerifyResult(
            status='verified',
            email=normalized,
            reason='verified',
            identity=identity,
            failed_attempts=row.failed_attempts,
            max_attempts=max(1, settings.ADMIN_LOGIN_CODE_MAX_VERIFY_ATTEMPTS),
        )

    row.failed_attempts += 1
    invalidated = False
    if row.failed_attempts >= max(1, settings.ADMIN_LOGIN_CODE_MAX_VERIFY_ATTEMPTS):
        row.invalidated_at = now
        invalidated = True
    db.commit()
    return AdminLoginCodeVerifyResult(
        status='invalid',
        email=normalized,
        reason='max_attempts_reached' if invalidated else 'invalid_code',
        failed_attempts=row.failed_attempts,
        max_attempts=max(1, settings.ADMIN_LOGIN_CODE_MAX_VERIFY_ATTEMPTS),
        invalidated=invalidated,
    )


def _hash_login_code(code: str) -> str:
    return hashlib.sha256(code.strip().encode('utf-8')).hexdigest()


def _deliver_login_code(settings: Settings, *, email: str, code: str) -> bool:
    from_header = _resolve_auth_from_header(settings)
    if not from_header or not settings.AUTH_SMTP_HOST:
        logger.warning('Auth SMTP is not configured. Admin login code delivery is disabled for %s.', email)
        return False

    message = EmailMessage()
    message['Subject'] = 'Tu codigo de acceso para Apuesta Pro'
    message['From'] = from_header
    message['To'] = email
    message.set_content(_build_login_code_text(code=code, ttl_minutes=settings.ADMIN_LOGIN_CODE_TTL_MINUTES))
    message.add_alternative(
        _build_login_code_html(code=code, ttl_minutes=settings.ADMIN_LOGIN_CODE_TTL_MINUTES),
        subtype='html',
    )

    try:
        with smtplib.SMTP(settings.AUTH_SMTP_HOST, settings.AUTH_SMTP_PORT, timeout=15) as server:
            if settings.AUTH_SMTP_USE_TLS:
                server.starttls()
            if settings.AUTH_SMTP_USERNAME:
                server.login(settings.AUTH_SMTP_USERNAME, settings.AUTH_SMTP_PASSWORD)
            server.send_message(message)
    except (TimeoutError, OSError, smtplib.SMTPException):
        logger.exception('SMTP delivery failed for %s. Admin login code was not issued.', email)
        return False
    return True


def _resolve_auth_from_header(settings: Settings) -> str | None:
    name, addr = parseaddr(settings.AUTH_EMAIL_FROM.strip())
    if _is_valid_email_address(addr):
        return formataddr((name.strip() or DEFAULT_AUTH_EMAIL_NAME, addr))

    smtp_username = settings.AUTH_SMTP_USERNAME.strip()
    if _is_valid_email_address(smtp_username):
        return formataddr((DEFAULT_AUTH_EMAIL_NAME, smtp_username))

    return None


def _is_valid_email_address(value: str) -> bool:
    candidate = value.strip()
    if not candidate or '@' not in candidate or any(char.isspace() for char in candidate):
        return False
    parsed_name, parsed_addr = parseaddr(candidate)
    return not parsed_name and parsed_addr == candidate


def _build_login_code_text(*, code: str, ttl_minutes: int) -> str:
    return '\n'.join(
        [
            'Tu codigo de acceso para Apuesta Pro',
            '',
            'Usa este codigo para entrar al panel:',
            '',
            code,
            '',
            f'Caduca en {max(1, ttl_minutes)} minutos.',
            'Si no has solicitado acceso, ignora este correo.',
        ]
    )


def _build_login_code_html(*, code: str, ttl_minutes: int) -> str:
    escaped_code = html.escape(code)
    safe_ttl_minutes = max(1, ttl_minutes)
    return f"""\
<!doctype html>
<html lang="es">
  <body style="margin:0;padding:24px;background:#f4efe7;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;color:#18181b;">
    <div style="max-width:560px;margin:0 auto;">
      <div style="border-radius:24px;background:#111111;padding:32px 28px;color:#fafaf9;">
        <p style="margin:0 0 12px;font-size:12px;letter-spacing:0.12em;text-transform:uppercase;color:#fbbf24;">Apuesta Pro</p>
        <h1 style="margin:0 0 16px;font-size:28px;line-height:1.2;font-weight:700;">Tu codigo de acceso</h1>
        <p style="margin:0 0 24px;font-size:16px;line-height:1.6;color:#d6d3d1;">
          Usa este codigo para entrar al panel de administracion.
        </p>
        <div style="margin:0 0 24px;padding:18px 20px;border-radius:18px;background:#fafaf9;color:#111111;font-size:36px;line-height:1;letter-spacing:0.2em;font-weight:700;text-align:center;">
          {escaped_code}
        </div>
        <p style="margin:0 0 8px;font-size:15px;line-height:1.6;color:#e7e5e4;">
          Caduca en {safe_ttl_minutes} minutos.
        </p>
        <p style="margin:0;font-size:14px;line-height:1.6;color:#a8a29e;">
          Si no has solicitado acceso, puedes ignorar este correo.
        </p>
      </div>
    </div>
  </body>
</html>
"""
