from __future__ import annotations

from app.database import effective_pool_size_for_role
from app.db_url import is_neon_pooled_url, looks_like_neon_url, normalize_database_url


def test_normalize_database_url_rewrites_postgres_scheme() -> None:
    value = normalize_database_url('postgres://user:pass@host/db?sslmode=require')
    assert value == 'postgresql+psycopg://user:pass@host/db?sslmode=require'


def test_normalize_database_url_rewrites_plain_postgresql_scheme() -> None:
    value = normalize_database_url('postgresql://user:pass@host/db?sslmode=require')
    assert value == 'postgresql+psycopg://user:pass@host/db?sslmode=require'


def test_normalize_database_url_keeps_psycopg_scheme() -> None:
    value = normalize_database_url('postgresql+psycopg://user:pass@host/db?sslmode=require')
    assert value == 'postgresql+psycopg://user:pass@host/db?sslmode=require'


def test_looks_like_neon_url_detects_neon_hosts() -> None:
    assert looks_like_neon_url('postgresql://user:pass@ep-example.us-east-1.aws.neon.tech/db')
    assert not looks_like_neon_url('postgresql://user:pass@localhost:5432/db')


def test_is_neon_pooled_url_detects_pooler_hosts() -> None:
    assert is_neon_pooled_url('postgresql://user:pass@ep-example-pooler.us-east-1.aws.neon.tech/db')
    assert not is_neon_pooled_url('postgresql://user:pass@ep-example.us-east-1.aws.neon.tech/db')


def test_effective_pool_size_for_worker_reserves_heartbeat_connection() -> None:
    assert effective_pool_size_for_role('worker', 1) == 2
    assert effective_pool_size_for_role('worker', 2) == 2
    assert effective_pool_size_for_role('worker', 3) == 3


def test_effective_pool_size_for_api_keeps_configured_value() -> None:
    assert effective_pool_size_for_role('api', 1) == 1
