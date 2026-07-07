from __future__ import annotations

import math
import logging
import time
from collections import deque
from dataclasses import dataclass
from functools import lru_cache
from threading import Lock

from app.core.settings import get_settings

try:  # pragma: no cover - exercised in integration/runtime, not unit tests.
    import redis
    from redis.exceptions import RedisError
except ImportError:  # pragma: no cover - development fallback.
    redis = None

    class RedisError(Exception):
        pass


logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RateLimitDecision:
    allowed: bool
    retry_after_seconds: int = 0


class FixedWindowRateLimiter:
    """In-memory sliding window limiter for low-volume auth endpoints."""

    def __init__(self) -> None:
        self._events: dict[str, deque[float]] = {}
        self._locks: dict[str, float] = {}
        self._lock = Lock()

    def allow(
        self,
        *,
        key: str,
        max_attempts: int,
        window_seconds: int,
        lockout_seconds: int = 0,
    ) -> RateLimitDecision:
        if max_attempts <= 0 or window_seconds <= 0:
            return RateLimitDecision(allowed=True)

        now = time.monotonic()
        window_start = now - window_seconds

        with self._lock:
            lock_expires_at = self._locks.get(key, 0.0)
            if lock_expires_at > now:
                retry_after = max(1, math.ceil(lock_expires_at - now))
                return RateLimitDecision(allowed=False, retry_after_seconds=retry_after)
            if lock_expires_at:
                self._locks.pop(key, None)

            attempts = self._events.setdefault(key, deque())
            while attempts and attempts[0] < window_start:
                attempts.popleft()

            if len(attempts) >= max_attempts:
                retry_after = max(1, math.ceil(window_seconds - (now - attempts[0])))
                if lockout_seconds > 0:
                    self._locks[key] = now + lockout_seconds
                    retry_after = max(retry_after, lockout_seconds)
                return RateLimitDecision(allowed=False, retry_after_seconds=retry_after)

            attempts.append(now)
            return RateLimitDecision(allowed=True)


class RateLimiterBackendError(RuntimeError):
    pass


class RedisFixedWindowRateLimiter:
    def __init__(self, client: object, *, prefix: str = 'apuesta:auth-rate') -> None:
        self._client = client
        self._prefix = prefix

    def allow(
        self,
        *,
        key: str,
        max_attempts: int,
        window_seconds: int,
        lockout_seconds: int = 0,
    ) -> RateLimitDecision:
        if max_attempts <= 0 or window_seconds <= 0:
            return RateLimitDecision(allowed=True)

        window_key = f'{self._prefix}:window:{key}'
        lock_key = f'{self._prefix}:lock:{key}'

        try:
            lock_ttl = int(self._client.ttl(lock_key))
            if lock_ttl > 0:
                return RateLimitDecision(allowed=False, retry_after_seconds=max(1, lock_ttl))

            attempts = int(self._client.incr(window_key))
            ttl = int(self._client.ttl(window_key))
            if attempts == 1 or ttl < 0:
                self._client.expire(window_key, window_seconds)
                ttl = window_seconds

            if attempts > max_attempts:
                retry_after = max(1, ttl if ttl > 0 else window_seconds)
                if lockout_seconds > 0:
                    self._client.set(lock_key, '1', ex=lockout_seconds, nx=True)
                    lock_ttl = int(self._client.ttl(lock_key))
                    if lock_ttl > 0:
                        retry_after = max(retry_after, lock_ttl)
                return RateLimitDecision(allowed=False, retry_after_seconds=retry_after)
        except RedisError as exc:  # pragma: no cover - depends on runtime backend.
            raise RateLimiterBackendError('Redis-backed auth rate limiter failed.') from exc

        return RateLimitDecision(allowed=True)


class AuthRateLimiter:
    def __init__(
        self,
        *,
        redis_url: str = '',
        socket_timeout_seconds: float = 1.5,
    ) -> None:
        self._fallback = FixedWindowRateLimiter()
        self._warned_fallback = False
        self._backend = self._build_backend(
            redis_url=redis_url,
            socket_timeout_seconds=socket_timeout_seconds,
        )

    def _build_backend(self, *, redis_url: str, socket_timeout_seconds: float) -> RedisFixedWindowRateLimiter | None:
        normalized_url = redis_url.strip()
        if not normalized_url or redis is None:
            return None

        try:
            client = redis.Redis.from_url(
                normalized_url,
                decode_responses=True,
                socket_timeout=socket_timeout_seconds,
                socket_connect_timeout=socket_timeout_seconds,
            )
            return RedisFixedWindowRateLimiter(client)
        except (RedisError, ValueError) as exc:  # pragma: no cover - runtime misconfiguration.
            logger.warning('Redis auth rate limiter unavailable, falling back to memory: %s', exc)
            return None

    def allow(
        self,
        *,
        key: str,
        max_attempts: int,
        window_seconds: int,
        lockout_seconds: int = 0,
    ) -> RateLimitDecision:
        if self._backend is not None:
            try:
                return self._backend.allow(
                    key=key,
                    max_attempts=max_attempts,
                    window_seconds=window_seconds,
                    lockout_seconds=lockout_seconds,
                )
            except RateLimiterBackendError as exc:
                if not self._warned_fallback:
                    logger.warning('Redis auth rate limiter failed, falling back to memory: %s', exc)
                    self._warned_fallback = True

        return self._fallback.allow(
            key=key,
            max_attempts=max_attempts,
            window_seconds=window_seconds,
            lockout_seconds=lockout_seconds,
        )


@lru_cache(maxsize=1)
def get_auth_rate_limiter() -> AuthRateLimiter:
    settings = get_settings()
    return AuthRateLimiter(
        redis_url=settings.REDIS_URL,
        socket_timeout_seconds=settings.REDIS_SOCKET_TIMEOUT_SECONDS,
    )
