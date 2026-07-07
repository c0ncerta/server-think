from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import datetime
import time
from typing import Any

import httpx

from app.core.rate_limiter import RateLimiter
from app.core.settings import Settings


@dataclass(slots=True)
class FootballDataMatch:
    external_id: str
    competition_code: str
    competition_name: str
    kickoff_utc: datetime
    status: str
    matchday: int | None
    home_team_name: str
    away_team_name: str
    home_team_aliases: list[str]
    away_team_aliases: list[str]
    home_goals: int | None
    away_goals: int | None
    home_crest_url: str | None = None
    away_crest_url: str | None = None
    group_name: str | None = None


@dataclass(slots=True)
class FootballDataStandingTeam:
    position: int
    team_name: str
    team_crest_url: str | None
    played: int
    won: int
    drawn: int
    lost: int
    goals_for: int
    goals_against: int
    goal_difference: int
    points: int


@dataclass(slots=True)
class FootballDataStandingGroup:
    group: str
    teams: list[FootballDataStandingTeam]


class FootballDataProvider:
    _COMPETITION_CODE_MAP: dict[str, str] = {
        'WC': 'WC',
        'PD': 'PD',
        'CL': 'CL',
        'EPL': 'PL',
    }

    def __init__(self, settings: Settings, rate_limiter: RateLimiter | None = None):
        self._base_url = settings.FOOTBALL_DATA_BASE_URL.rstrip('/')
        self._token = settings.FOOTBALL_DATA_TOKEN
        self._timeout = settings.REQUEST_TIMEOUT_SECONDS
        self._max_retries = max(0, int(settings.PROVIDER_HTTP_MAX_RETRIES))
        self._retry_backoff = max(0.0, float(settings.PROVIDER_HTTP_RETRY_BACKOFF_SECONDS))
        self._rate_limiter = rate_limiter
        self._warnings: list[str] = []

    def fetch_matches(self, competition_code: str, season: int) -> list[FootballDataMatch]:
        if not self._token:
            raise RuntimeError('FOOTBALL_DATA_TOKEN is required to ingest real matches.')

        requested_code = competition_code.strip().upper()
        upstream_code = self._COMPETITION_CODE_MAP.get(requested_code, requested_code)
        url = f'{self._base_url}/competitions/{upstream_code}/matches'
        headers = {'X-Auth-Token': self._token}
        params = {'season': season}
        payload = self._request_json(
            url=url,
            headers=headers,
            params=params,
            scope=f'matches competition={requested_code} upstream={upstream_code} season={season}',
        )

        competition = payload.get('competition', {})
        competition_name = str(competition.get('name') or competition_code)

        items: list[FootballDataMatch] = []
        for raw in payload.get('matches', []):
            home = raw.get('homeTeam', {})
            away = raw.get('awayTeam', {})
            score = raw.get('score', {}).get('fullTime', {})

            kickoff_raw = raw.get('utcDate')
            if not kickoff_raw:
                continue

            kickoff_utc = datetime.fromisoformat(str(kickoff_raw).replace('Z', '+00:00'))

            home_aliases = [
                str(value)
                for value in [home.get('shortName'), home.get('tla')]
                if value
            ]
            away_aliases = [
                str(value)
                for value in [away.get('shortName'), away.get('tla')]
                if value
            ]

            items.append(
                FootballDataMatch(
                    external_id=str(raw.get('id')),
                    competition_code=requested_code,
                    competition_name=competition_name,
                    kickoff_utc=kickoff_utc,
                    status=str(raw.get('status') or 'SCHEDULED'),
                    matchday=raw.get('matchday'),
                    home_team_name=str(home.get('name') or '').strip(),
                    away_team_name=str(away.get('name') or '').strip(),
                    home_team_aliases=home_aliases,
                    away_team_aliases=away_aliases,
                    home_goals=score.get('home'),
                    away_goals=score.get('away'),
                    home_crest_url=home.get('crest') or None,
                    away_crest_url=away.get('crest') or None,
                    group_name=_format_group_name(raw.get('group')),
                )
            )

        return items

    def fetch_standings(self, competition_code: str, season: int) -> list[FootballDataStandingGroup]:
        if not self._token:
            raise RuntimeError('FOOTBALL_DATA_TOKEN is required to ingest standings.')

        requested_code = competition_code.strip().upper()
        upstream_code = self._COMPETITION_CODE_MAP.get(requested_code, requested_code)
        url = f'{self._base_url}/competitions/{upstream_code}/standings'
        headers = {'X-Auth-Token': self._token}
        params = {'season': season}
        payload = self._request_json(
            url=url,
            headers=headers,
            params=params,
            scope=f'standings competition={requested_code} upstream={upstream_code} season={season}',
        )

        groups: list[FootballDataStandingGroup] = []
        for raw_standing in payload.get('standings', []):
            if not isinstance(raw_standing, dict):
                continue
            standing_type = str(raw_standing.get('type') or '').strip().upper()
            if standing_type and standing_type != 'TOTAL':
                continue
            raw_group = str(raw_standing.get('group') or raw_standing.get('stage') or '').strip()
            group_name = raw_group.replace('_', ' ').title() if raw_group else 'General'
            teams: list[FootballDataStandingTeam] = []
            for raw_row in raw_standing.get('table', []):
                if not isinstance(raw_row, dict):
                    continue
                raw_team = raw_row.get('team') if isinstance(raw_row.get('team'), dict) else {}
                team_name = str(raw_team.get('name') or raw_row.get('teamName') or '').strip()
                if not team_name:
                    continue
                teams.append(
                    FootballDataStandingTeam(
                        position=_as_int(raw_row.get('position')),
                        team_name=team_name,
                        team_crest_url=raw_team.get('crest') or None,
                        played=_as_int(raw_row.get('playedGames')),
                        won=_as_int(raw_row.get('won')),
                        drawn=_as_int(raw_row.get('draw')),
                        lost=_as_int(raw_row.get('lost')),
                        goals_for=_as_int(raw_row.get('goalsFor')),
                        goals_against=_as_int(raw_row.get('goalsAgainst')),
                        goal_difference=_as_int(raw_row.get('goalDifference')),
                        points=_as_int(raw_row.get('points')),
                    )
                )
            if teams:
                groups.append(FootballDataStandingGroup(group=group_name, teams=teams))
        return groups

    def consume_warnings(self) -> list[str]:
        warnings = self._warnings[:]
        self._warnings.clear()
        return warnings

    def _request_json(
        self,
        *,
        url: str,
        headers: dict[str, str],
        params: dict[str, Any],
        scope: str,
    ) -> dict[str, Any]:
        last_exc: Exception | None = None
        for attempt in range(self._max_retries + 1):
            if self._rate_limiter:
                self._rate_limiter.wait()
            try:
                with httpx.Client(timeout=self._timeout) as client:
                    response = client.get(url, headers=headers, params=params)
                    response.raise_for_status()
                    payload = response.json()
                    if not isinstance(payload, dict):
                        raise ValueError('Unexpected football-data payload shape.')
                    return payload
            except httpx.HTTPStatusError as exc:
                status = exc.response.status_code if exc.response is not None else 0
                retryable = status == 429 or status >= 500
                if retryable and attempt < self._max_retries:
                    self._warnings.append(
                        f'provider=football-data.org code=http_{status} scope={scope} retry={attempt + 1}'
                    )
                    self._sleep_backoff(attempt)
                    continue
                self._warnings.append(
                    f'provider=football-data.org code=http_{status} scope={scope} attempts={attempt + 1}'
                )
                raise
            except httpx.RequestError as exc:
                last_exc = exc
                if attempt < self._max_retries:
                    self._warnings.append(
                        f'provider=football-data.org code=request_error type={exc.__class__.__name__} scope={scope} retry={attempt + 1}'
                    )
                    self._sleep_backoff(attempt)
                    continue
                self._warnings.append(
                    f'provider=football-data.org code=request_error type={exc.__class__.__name__} scope={scope} attempts={attempt + 1}'
                )
                raise
            except ValueError as exc:
                last_exc = exc
                self._warnings.append(
                    f'provider=football-data.org code=payload_error scope={scope} attempts={attempt + 1}'
                )
                raise

        if last_exc is not None:
            raise last_exc
        raise RuntimeError('football-data request failed unexpectedly')

    def _sleep_backoff(self, attempt: int) -> None:
        if self._retry_backoff <= 0:
            return
        base = self._retry_backoff * (2 ** attempt)
        jitter = base * (0.5 + random.random() * 0.5)  # [50%-100%] of base
        time.sleep(jitter)


def _as_int(value: Any) -> int:
    if value is None or isinstance(value, bool):
        return 0
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _format_group_name(value: Any) -> str | None:
    raw = str(value or '').strip()
    if not raw:
        return None
    return raw.replace('_', ' ').title()
