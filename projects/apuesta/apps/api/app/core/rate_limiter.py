from __future__ import annotations

import time
from threading import Lock


class RateLimiter:
    """Thread-safe rate limiter for synchronous API calls."""

    def __init__(self, min_interval_seconds: float = 1.0):
        self._min_interval = min_interval_seconds
        self._last_call_time = 0.0
        self._lock = Lock()

    def wait(self) -> None:
        """Block until enough time has elapsed since the last call."""
        with self._lock:
            now = time.monotonic()
            elapsed = now - self._last_call_time
            if elapsed < self._min_interval:
                time.sleep(self._min_interval - elapsed)
            self._last_call_time = time.monotonic()
