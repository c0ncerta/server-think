from __future__ import annotations

import logging
from typing import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.settings import get_runtime_role, get_settings
from app.db_url import is_neon_pooled_url, looks_like_neon_url, normalize_database_url

logger = logging.getLogger(__name__)

settings = get_settings()


def effective_pool_size_for_role(role: str, configured_pool_size: int) -> int:
    normalized = max(1, configured_pool_size)
    # The worker uses one session for job execution and a second one for the
    # heartbeat thread that updates `heartbeat_at` while the job is running.
    if role == 'worker':
        return max(2, normalized)
    return normalized


def _runtime_database_url() -> str:
    candidate = settings.DATABASE_URL_POOLED or settings.DATABASE_URL
    normalized = normalize_database_url(candidate)
    if not normalized:
        raise RuntimeError('DATABASE_URL or DATABASE_URL_POOLED must be configured.')
    return normalized


def direct_database_url() -> str:
    candidate = settings.DATABASE_URL_DIRECT or settings.DATABASE_URL or settings.DATABASE_URL_POOLED
    normalized = normalize_database_url(candidate)
    if not normalized:
        raise RuntimeError('DATABASE_URL_DIRECT or DATABASE_URL must be configured.')
    return normalized


def validate_runtime_database_url() -> None:
    runtime_url = _runtime_database_url()
    if not looks_like_neon_url(runtime_url):
        return

    if is_neon_pooled_url(runtime_url):
        return

    message = (
        'Runtime DATABASE_URL points to Neon without a pooled endpoint. '
        'Configure DATABASE_URL_POOLED (recommended) or a pooled DATABASE_URL.'
    )
    if settings.DB_REQUIRE_NEON_POOLED:
        raise RuntimeError(message)
    logger.warning(message)


validate_runtime_database_url()

runtime_role = get_runtime_role()
effective_pool_size = effective_pool_size_for_role(runtime_role, settings.DB_POOL_SIZE)

engine = create_engine(
    _runtime_database_url(),
    pool_pre_ping=True,
    pool_use_lifo=True,
    pool_size=effective_pool_size,
    max_overflow=max(0, settings.DB_MAX_OVERFLOW),
    pool_timeout=max(1.0, settings.DB_POOL_TIMEOUT_SECONDS),
    pool_recycle=max(30, settings.DB_POOL_RECYCLE_SECONDS),
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
