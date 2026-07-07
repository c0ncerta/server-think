from __future__ import annotations

import random
import signal
from dataclasses import dataclass
from datetime import datetime
import time

from understatapi import UnderstatClient

# Default timeout for Understat requests (seconds).
_UNDERSTAT_TIMEOUT_SECONDS = 30.0


@dataclass(slots=True)
class UnderstatMatchXG:
    kickoff_utc: datetime
    home_team_name: str
    away_team_name: str
    home_xg: float
    away_xg: float


class UnderstatProvider:
    """Fetch finished match xG from Understat (no API key required)."""

    _LEAGUE_BY_COMPETITION: dict[str, str] = {
        'PD': 'La_Liga',
        'EPL': 'EPL',
    }

    def __init__(
        self,
        *,
        max_retries: int = 2,
        retry_backoff_seconds: float = 0.5,
        timeout_seconds: float = _UNDERSTAT_TIMEOUT_SECONDS,
    ) -> None:
        self._client = UnderstatClient()
        self._max_retries = max(0, int(max_retries))
        self._retry_backoff = max(0.0, float(retry_backoff_seconds))
        self._timeout = max(5.0, float(timeout_seconds))
        self._warnings: list[str] = []

    def fetch_match_xg(self, *, competition_code: str, season: int) -> list[UnderstatMatchXG]:
        league = self._LEAGUE_BY_COMPETITION.get(competition_code.upper())
        if not league:
            return []

        raw = self._fetch_raw_with_retry(league=league, season=season)
        if not raw:
            return []

        items: list[UnderstatMatchXG] = []
        for row in raw:
            if not bool(row.get('isResult')):
                continue

            xg = row.get('xG') or {}
            h = row.get('h') or {}
            a = row.get('a') or {}
            dt_raw = row.get('datetime')
            if not dt_raw:
                continue

            try:
                kickoff = datetime.fromisoformat(str(dt_raw))
                home_xg = float(xg.get('h'))
                away_xg = float(xg.get('a'))
            except (TypeError, ValueError):
                continue

            home_name = str(h.get('title') or '').strip()
            away_name = str(a.get('title') or '').strip()
            if not home_name or not away_name:
                continue

            items.append(
                UnderstatMatchXG(
                    kickoff_utc=kickoff,
                    home_team_name=home_name,
                    away_team_name=away_name,
                    home_xg=home_xg,
                    away_xg=away_xg,
                )
            )

        return items

    @property
    def supported_competitions(self) -> set[str]:
        return set(self._LEAGUE_BY_COMPETITION.keys())

    def consume_warnings(self) -> list[str]:
        warnings = self._warnings[:]
        self._warnings.clear()
        return warnings

    def _fetch_raw_with_retry(self, *, league: str, season: int) -> list[dict]:
        for attempt in range(self._max_retries + 1):
            try:
                return self._fetch_with_timeout(league=league, season=season)
            except TimeoutError:
                self._warnings.append(
                    f'provider=understat code=timeout scope=match_xg league={league} season={season} '
                    f'timeout={self._timeout}s attempts={attempt + 1}'
                )
                if attempt < self._max_retries:
                    self._sleep_backoff(attempt)
                    continue
                return []
            except Exception as exc:  # pragma: no cover - depends on upstream behavior
                if attempt < self._max_retries:
                    self._warnings.append(
                        f'provider=understat code=request_error type={exc.__class__.__name__} scope=match_xg league={league} season={season} retry={attempt + 1}'
                    )
                    self._sleep_backoff(attempt)
                    continue
                self._warnings.append(
                    f'provider=understat code=request_error type={exc.__class__.__name__} scope=match_xg league={league} season={season} attempts={attempt + 1}'
                )
                return []
        return []

    def _fetch_with_timeout(self, *, league: str, season: int) -> list[dict]:
        """Fetch with a SIGALRM-based timeout to prevent indefinite hangs."""
        old_handler = signal.getsignal(signal.SIGALRM)
        try:
            signal.signal(signal.SIGALRM, _timeout_handler)
            signal.alarm(int(self._timeout))
            result = self._client.league(league).get_match_data(season=str(season))
            signal.alarm(0)
            return result
        finally:
            signal.alarm(0)
            signal.signal(signal.SIGALRM, old_handler)

    def _sleep_backoff(self, attempt: int) -> None:
        if self._retry_backoff <= 0:
            return
        base = self._retry_backoff * (2 ** attempt)
        jitter = base * (0.5 + random.random() * 0.5)  # [50%-100%] of base
        time.sleep(jitter)


def _timeout_handler(signum: int, frame: object) -> None:
    raise TimeoutError('Understat request timed out')
