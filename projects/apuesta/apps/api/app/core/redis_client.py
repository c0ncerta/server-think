from __future__ import annotations

import logging
from functools import lru_cache

from app.core.settings import get_settings

try:  # pragma: no cover - runtime import path.
    import redis
    from redis.exceptions import RedisError
except ImportError:  # pragma: no cover - local fallback.
    redis = None

    class RedisError(Exception):
        pass


logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def get_redis_client():
    settings = get_settings()
    if redis is None or not settings.REDIS_URL.strip():
        return None

    return redis.Redis.from_url(
        settings.REDIS_URL.strip(),
        decode_responses=True,
        socket_timeout=settings.REDIS_SOCKET_TIMEOUT_SECONDS,
        socket_connect_timeout=settings.REDIS_SOCKET_TIMEOUT_SECONDS,
    )
