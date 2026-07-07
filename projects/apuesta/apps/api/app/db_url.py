from __future__ import annotations

from urllib.parse import urlparse


def normalize_database_url(url: str) -> str:
    value = url.strip()
    if value.startswith('postgres://'):
        return 'postgresql+psycopg://' + value[len('postgres://'):]
    if value.startswith('postgresql://') and not value.startswith('postgresql+'):
        return 'postgresql+psycopg://' + value[len('postgresql://'):]
    return value


def looks_like_neon_url(url: str) -> bool:
    normalized = normalize_database_url(url)
    hostname = (urlparse(normalized).hostname or '').lower()
    return 'neon.tech' in hostname


def is_neon_pooled_url(url: str) -> bool:
    normalized = normalize_database_url(url)
    hostname = (urlparse(normalized).hostname or '').lower()
    return '-pooler.' in hostname or '.pooler.' in hostname
