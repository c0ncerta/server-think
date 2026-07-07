from __future__ import annotations

from app.core.auth_rate_limiter import AuthRateLimiter, FixedWindowRateLimiter, RedisFixedWindowRateLimiter


def test_fixed_window_rate_limiter_blocks_after_max_attempts() -> None:
    limiter = FixedWindowRateLimiter()

    assert limiter.allow(key='auth:test', max_attempts=2, window_seconds=60).allowed is True
    assert limiter.allow(key='auth:test', max_attempts=2, window_seconds=60).allowed is True

    blocked = limiter.allow(key='auth:test', max_attempts=2, window_seconds=60)
    assert blocked.allowed is False
    assert blocked.retry_after_seconds >= 1


def test_fixed_window_rate_limiter_ignores_disabled_limits() -> None:
    limiter = FixedWindowRateLimiter()

    assert limiter.allow(key='auth:test', max_attempts=0, window_seconds=60).allowed is True
    assert limiter.allow(key='auth:test', max_attempts=1, window_seconds=0).allowed is True


def test_fixed_window_rate_limiter_lockout_persists_after_burst() -> None:
    limiter = FixedWindowRateLimiter()

    assert limiter.allow(key='auth:test', max_attempts=1, window_seconds=60, lockout_seconds=30).allowed is True

    blocked = limiter.allow(key='auth:test', max_attempts=1, window_seconds=60, lockout_seconds=30)
    assert blocked.allowed is False
    assert blocked.retry_after_seconds >= 30

    locked = limiter.allow(key='auth:test', max_attempts=1, window_seconds=60, lockout_seconds=30)
    assert locked.allowed is False
    assert locked.retry_after_seconds >= 1


class FakeRedis:
    def __init__(self) -> None:
        self.store: dict[str, int] = {}
        self.ttls: dict[str, int] = {}

    def ttl(self, key: str) -> int:
        return self.ttls.get(key, -2)

    def incr(self, key: str) -> int:
        current = self.store.get(key, 0) + 1
        self.store[key] = current
        return current

    def expire(self, key: str, seconds: int) -> bool:
        self.ttls[key] = seconds
        return True

    def set(self, key: str, value: str, *, ex: int, nx: bool = False) -> bool:
        if nx and key in self.store:
            return False
        self.store[key] = 1
        self.ttls[key] = ex
        return True


def test_redis_fixed_window_rate_limiter_blocks_with_lockout() -> None:
    limiter = RedisFixedWindowRateLimiter(FakeRedis())

    assert limiter.allow(key='auth:test', max_attempts=1, window_seconds=60, lockout_seconds=45).allowed is True

    blocked = limiter.allow(key='auth:test', max_attempts=1, window_seconds=60, lockout_seconds=45)
    assert blocked.allowed is False
    assert blocked.retry_after_seconds >= 45


def test_auth_rate_limiter_falls_back_to_memory_when_redis_missing() -> None:
    limiter = AuthRateLimiter(redis_url='', socket_timeout_seconds=0.1)

    assert limiter.allow(key='auth:test', max_attempts=1, window_seconds=60).allowed is True
    assert limiter.allow(key='auth:test', max_attempts=1, window_seconds=60).allowed is False
