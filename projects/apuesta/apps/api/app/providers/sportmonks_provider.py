from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
import time
from typing import Any

import httpx

from app.core.rate_limiter import RateLimiter
from app.core.settings import Settings

_SEASON_CHUNK_DAYS = 100
_PAGE_SIZE = 50


@dataclass(slots=True)
class SportmonksMatchXG:
    kickoff_utc: datetime
    home_team_name: str
    away_team_name: str
    home_xg: float | None
    away_xg: float | None
    provider_fixture_id: str | None = None
    raw_payload: dict[str, Any] | None = None
    metric_rows: list[dict[str, Any]] | None = None


class SportmonksProvider:
    """Fetch match xG from Sportmonks fixtures API."""

    def __init__(self, settings: Settings, rate_limiter: RateLimiter | None = None):
        self._base_url = settings.SPORTMONKS_BASE_URL.rstrip('/')
        self._token = settings.SPORTMONKS_API_TOKEN
        self._timeout = settings.REQUEST_TIMEOUT_SECONDS
        self._max_retries = max(0, int(settings.PROVIDER_HTTP_MAX_RETRIES))
        self._retry_backoff = max(0.0, float(settings.PROVIDER_HTTP_RETRY_BACKOFF_SECONDS))
        self._rate_limiter = rate_limiter
        self._warnings: list[str] = []
        self._league_filter_key = str(settings.SPORTMONKS_LEAGUE_FILTER_KEY or '').strip() or 'fixtureLeagues'
        self._enabled_competitions = _parse_competitions(settings.SPORTMONKS_XG_COMPETITIONS)
        self._league_id_by_competition: dict[str, int] = {}
        if settings.SPORTMONKS_LEAGUE_ID_WC is not None:
            self._league_id_by_competition['WC'] = int(settings.SPORTMONKS_LEAGUE_ID_WC)
        if settings.SPORTMONKS_LEAGUE_ID_PD is not None:
            self._league_id_by_competition['PD'] = int(settings.SPORTMONKS_LEAGUE_ID_PD)
        if settings.SPORTMONKS_LEAGUE_ID_CL is not None:
            self._league_id_by_competition['CL'] = int(settings.SPORTMONKS_LEAGUE_ID_CL)
        if settings.SPORTMONKS_LEAGUE_ID_EPL is not None:
            self._league_id_by_competition['EPL'] = int(settings.SPORTMONKS_LEAGUE_ID_EPL)

    def fetch_match_xg(
        self,
        *,
        competition_code: str,
        season: int,
        include_without_xg: bool = False,
        date_from: date | None = None,
        date_to: date | None = None,
    ) -> list[SportmonksMatchXG]:
        competition = competition_code.strip().upper()
        if competition not in self._enabled_competitions:
            return []
        league_id = self._league_id_by_competition.get(competition)
        if league_id is None:
            self._warnings.append(
                f'provider=sportmonks code=league_id_missing scope=match_xg '
                f'competition={competition} season={season}'
            )
            return []
        if not self._token:
            raise RuntimeError('SPORTMONKS_API_TOKEN is required to ingest Sportmonks xG.')

        season_start, season_end = _season_window(season)
        start_date = date_from or season_start
        end_date = date_to or season_end
        if start_date < season_start:
            start_date = season_start
        if end_date > season_end:
            end_date = season_end
        if start_date > end_date:
            return []

        rows: list[SportmonksMatchXG] = []
        seen: set[tuple[datetime, str, str]] = set()
        current = start_date
        while current <= end_date:
            chunk_end = min(end_date, current + timedelta(days=_SEASON_CHUNK_DAYS - 1))
            fixtures = self._fetch_fixture_chunk(
                competition_code=competition,
                date_from=current,
                date_to=chunk_end,
            )
            for fixture in fixtures:
                parsed = self._parse_fixture_xg(fixture, competition_code=competition)
                if parsed is None:
                    continue
                if not include_without_xg and (parsed.home_xg is None or parsed.away_xg is None):
                    continue
                dedupe_key = (
                    parsed.kickoff_utc,
                    parsed.home_team_name.casefold(),
                    parsed.away_team_name.casefold(),
                )
                if dedupe_key in seen:
                    continue
                seen.add(dedupe_key)
                rows.append(parsed)
            current = chunk_end + timedelta(days=1)
        return rows

    def consume_warnings(self) -> list[str]:
        warnings = self._warnings[:]
        self._warnings.clear()
        return warnings

    def _fetch_fixture_chunk(
        self,
        *,
        competition_code: str,
        date_from: date,
        date_to: date,
    ) -> list[dict[str, Any]]:
        url = f'{self._base_url}/fixtures/between/{date_from.isoformat()}/{date_to.isoformat()}'
        league_id = self._league_id_by_competition[competition_code]
        items: list[dict[str, Any]] = []
        page = 1
        max_pages = 100
        while page <= max_pages:
            params: dict[str, Any] = {
                'api_token': self._token,
                'include': 'participants;league;scores;statistics.type;xgFixture',
                'per_page': _PAGE_SIZE,
                'page': page,
            }
            league_filter = self._build_league_filter_param(league_id)
            if league_filter is not None:
                filter_key, filter_value = league_filter
                params[filter_key] = filter_value

            payload = self._request_json(
                url=url,
                params=params,
                scope=(
                    f'fixtures competition={competition_code} from={date_from.isoformat()} '
                    f'to={date_to.isoformat()} page={page}'
                ),
            )
            if payload is None:
                break

            chunk_rows = _extract_rows(payload)
            if chunk_rows:
                items.extend(chunk_rows)

            next_page = _extract_next_page(payload, current_page=page)
            if next_page is None or next_page <= page:
                break
            page = next_page

        return items

    def _build_league_filter_param(self, league_id: int) -> tuple[str, str] | None:
        raw_filter = self._league_filter_key.strip()
        if not raw_filter:
            return None

        # Sportmonks v3 fixture filtering uses `filters=<filterName>:<id>`.
        # Keep accepting the legacy `leagues` value used in older project docs.
        if '{league_id}' in raw_filter:
            return ('filters', raw_filter.format(league_id=league_id))

        normalized = raw_filter.casefold()
        if normalized in {'filters', 'leagues', 'fixtureleagues'}:
            return ('filters', f'fixtureLeagues:{league_id}')
        return ('filters', f'{raw_filter}:{league_id}')

    def _parse_fixture_xg(
        self,
        fixture: dict[str, Any],
        *,
        competition_code: str,
    ) -> SportmonksMatchXG | None:
        league_id = self._league_id_by_competition.get(competition_code)
        if league_id is not None and not _fixture_matches_league(fixture, league_id):
            return None

        kickoff = _extract_kickoff_utc(fixture)
        if kickoff is None:
            return None

        home_name, away_name, home_pid, away_pid = _extract_team_context(fixture)
        if not home_name or not away_name:
            return None

        pair = _extract_xg_pair(
            fixture,
            home_participant_id=home_pid,
            away_participant_id=away_pid,
        )
        home_xg: float | None = None
        away_xg: float | None = None
        if pair is not None:
            home_xg, away_xg = pair
        fixture_id = _extract_fixture_id(fixture)
        metric_rows = _build_metric_rows(home_xg, away_xg)
        metric_rows.extend(
            _extract_additional_metric_rows(
                fixture,
                home_participant_id=home_pid,
                away_participant_id=away_pid,
            )
        )
        metric_rows = _dedupe_metric_rows(metric_rows)
        return SportmonksMatchXG(
            kickoff_utc=kickoff,
            home_team_name=home_name,
            away_team_name=away_name,
            home_xg=home_xg,
            away_xg=away_xg,
            provider_fixture_id=fixture_id,
            raw_payload=fixture,
            metric_rows=metric_rows,
        )

    def _request_json(self, *, url: str, params: dict[str, Any], scope: str) -> dict[str, Any] | None:
        for attempt in range(self._max_retries + 1):
            if self._rate_limiter is not None:
                self._rate_limiter.wait()
            try:
                with httpx.Client(timeout=self._timeout) as client:
                    response = client.get(url, params=params)
                    response.raise_for_status()
                    payload = response.json()
                    if not isinstance(payload, dict):
                        self._warnings.append(
                            f'provider=sportmonks code=payload_error scope={scope} attempts={attempt + 1}'
                        )
                        return None
                    return payload
            except httpx.HTTPStatusError as exc:
                status = exc.response.status_code if exc.response is not None else 0
                retryable = status == 429 or status >= 500
                if retryable and attempt < self._max_retries:
                    self._warnings.append(
                        f'provider=sportmonks code=http_{status} scope={scope} retry={attempt + 1}'
                    )
                    self._sleep_backoff(attempt)
                    continue
                self._warnings.append(
                    f'provider=sportmonks code=http_{status} scope={scope} attempts={attempt + 1}'
                )
                return None
            except httpx.RequestError as exc:
                if attempt < self._max_retries:
                    self._warnings.append(
                        f'provider=sportmonks code=request_error type={exc.__class__.__name__} '
                        f'scope={scope} retry={attempt + 1}'
                    )
                    self._sleep_backoff(attempt)
                    continue
                self._warnings.append(
                    f'provider=sportmonks code=request_error type={exc.__class__.__name__} '
                    f'scope={scope} attempts={attempt + 1}'
                )
                return None
            except ValueError:
                self._warnings.append(
                    f'provider=sportmonks code=payload_error scope={scope} attempts={attempt + 1}'
                )
                return None
        return None

    def _sleep_backoff(self, attempt: int) -> None:
        if self._retry_backoff <= 0:
            return
        base = self._retry_backoff * (2 ** attempt)
        jitter = base * (0.5 + random.random() * 0.5)
        time.sleep(jitter)


def _parse_competitions(value: str) -> set[str]:
    return {
        code.strip().upper()
        for code in str(value or '').split(',')
        if code and code.strip()
    }


def _season_window(season: int) -> tuple[date, date]:
    # European-season default (Jul -> Jun), with small buffer into July.
    return date(season, 7, 1), date(season + 1, 7, 15)


def _extract_rows(payload: dict[str, Any]) -> list[dict[str, Any]]:
    data = payload.get('data')
    if isinstance(data, list):
        return [item for item in data if isinstance(item, dict)]
    if isinstance(data, dict):
        nested = data.get('data')
        if isinstance(nested, list):
            return [item for item in nested if isinstance(item, dict)]
    return []


def _extract_fixture_id(fixture: dict[str, Any]) -> str | None:
    raw_id = fixture.get('id') or fixture.get('fixture_id') or fixture.get('fixtureId')
    if raw_id is None:
        return None
    text = str(raw_id).strip()
    return text or None


def _build_metric_rows(home_xg: float | None, away_xg: float | None) -> list[dict[str, Any]]:
    if home_xg is None or away_xg is None:
        return []
    return [
        {
            'metric_key': 'expected_goals',
            'metric_value': home_xg,
            'side': 'HOME',
            'period_key': 'FT',
            'participant_scope': 'team',
            'participant_name': 'home',
            'source_path': 'xg',
        },
        {
            'metric_key': 'expected_goals',
            'metric_value': away_xg,
            'side': 'AWAY',
            'period_key': 'FT',
            'participant_scope': 'team',
            'participant_name': 'away',
            'source_path': 'xg',
        },
        {
            'metric_key': 'expected_goals_total',
            'metric_value': home_xg + away_xg,
            'side': 'MATCH',
            'period_key': 'FT',
            'participant_scope': 'match',
            'participant_name': 'match',
            'source_path': 'xg',
        },
    ]


def _extract_additional_metric_rows(
    fixture: dict[str, Any],
    *,
    home_participant_id: int | None,
    away_participant_id: int | None,
) -> list[dict[str, Any]]:
    metric_rows: list[dict[str, Any]] = []
    relation_keys = ('statistics', 'scores', 'stats')
    for relation_key in relation_keys:
        for row in _extract_relation_rows(fixture.get(relation_key)):
            metric = _build_metric_row_from_relation(
                row,
                relation_key=relation_key,
                home_participant_id=home_participant_id,
                away_participant_id=away_participant_id,
            )
            if metric is not None:
                metric_rows.append(metric)
    return metric_rows


def _build_metric_row_from_relation(
    row: dict[str, Any],
    *,
    relation_key: str,
    home_participant_id: int | None,
    away_participant_id: int | None,
) -> dict[str, Any] | None:
    metric_key = _extract_metric_key(row)
    if not metric_key:
        return None

    metric_value = _extract_numeric_value(row)
    if metric_value is None:
        return None

    side = _resolve_metric_side(
        row,
        home_participant_id=home_participant_id,
        away_participant_id=away_participant_id,
    )
    period_key = _extract_period_key(row)
    participant_scope = 'team' if side in {'HOME', 'AWAY'} else 'match'
    participant_name = _extract_participant_name(row)
    source_path = f'{relation_key}.{metric_key}'

    return {
        'metric_key': metric_key,
        'metric_value': metric_value,
        'side': side,
        'period_key': period_key,
        'participant_scope': participant_scope,
        'participant_name': participant_name,
        'source_path': source_path,
    }


def _extract_metric_key(row: dict[str, Any]) -> str:
    candidates: list[str] = []
    for key in ('metric_key', 'code', 'name', 'type', 'description'):
        value = row.get(key)
        if isinstance(value, str) and value.strip():
            candidates.append(value)

    stat_type = row.get('type')
    if isinstance(stat_type, dict):
        for key in ('developer_name', 'code', 'name', 'description'):
            value = stat_type.get(key)
            if isinstance(value, str) and value.strip():
                candidates.append(value)

    for candidate in candidates:
        normalized = _normalize_metric_key(candidate)
        if normalized:
            return normalized
    return ''


def _normalize_metric_key(value: str) -> str:
    text = str(value).strip().lower()
    if not text:
        return ''
    normalized = ''.join(ch if ch.isalnum() else '_' for ch in text)
    normalized = normalized.strip('_')
    while '__' in normalized:
        normalized = normalized.replace('__', '_')
    return normalized


def _resolve_metric_side(
    row: dict[str, Any],
    *,
    home_participant_id: int | None,
    away_participant_id: int | None,
) -> str:
    participant_id = _as_int(
        row.get('participant_id')
        or row.get('team_id')
        or row.get('participantId')
    )
    if participant_id is not None and participant_id == home_participant_id:
        return 'HOME'
    if participant_id is not None and participant_id == away_participant_id:
        return 'AWAY'

    location = _extract_location(row)
    if location == 'home':
        return 'HOME'
    if location == 'away':
        return 'AWAY'
    return 'MATCH'


def _extract_period_key(row: dict[str, Any]) -> str:
    candidates: list[Any] = [
        row.get('period'),
        row.get('period_key'),
        row.get('time'),
    ]
    stat_type = row.get('type')
    if isinstance(stat_type, dict):
        candidates.append(stat_type.get('period'))
        candidates.append(stat_type.get('period_key'))
    for raw in candidates:
        if raw is None:
            continue
        text = str(raw).strip().upper()
        if text:
            return text
    return 'FT'


def _extract_participant_name(row: dict[str, Any]) -> str:
    participant = row.get('participant')
    if isinstance(participant, dict):
        value = participant.get('name') or participant.get('short_name')
        if value:
            return str(value).strip()
    for key in ('participant_name', 'team_name', 'name'):
        value = row.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ''


def _dedupe_metric_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    deduped: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str, str, str]] = set()
    for row in rows:
        key = (
            str(row.get('metric_key') or ''),
            str(row.get('side') or ''),
            str(row.get('period_key') or ''),
            str(row.get('participant_name') or ''),
            str(row.get('source_path') or ''),
        )
        if key in seen:
            continue
        seen.add(key)
        deduped.append(row)
    return deduped


def _extract_next_page(payload: dict[str, Any], *, current_page: int) -> int | None:
    pagination = payload.get('pagination')
    if not isinstance(pagination, dict):
        meta = payload.get('meta')
        if isinstance(meta, dict):
            meta_pagination = meta.get('pagination')
            if isinstance(meta_pagination, dict):
                pagination = meta_pagination

    if isinstance(pagination, dict):
        next_page = _as_int(
            pagination.get('next_page')
            or pagination.get('nextPage')
            or pagination.get('next')
        )
        if next_page is not None:
            return next_page
        has_more = pagination.get('has_more')
        if has_more is None:
            has_more = pagination.get('hasMore')
        if bool(has_more):
            return current_page + 1
        total_pages = _as_int(
            pagination.get('last_page')
            or pagination.get('lastPage')
            or pagination.get('total_pages')
            or pagination.get('totalPages')
        )
        if total_pages is not None and current_page < total_pages:
            return current_page + 1

    links = payload.get('links')
    if isinstance(links, dict) and links.get('next'):
        return current_page + 1
    return None


def _fixture_matches_league(fixture: dict[str, Any], league_id: int) -> bool:
    fixture_league_id = _as_int(
        fixture.get('league_id')
        or fixture.get('leagueId')
        or fixture.get('leagueID')
    )
    if fixture_league_id is None:
        league_obj = fixture.get('league')
        if isinstance(league_obj, dict):
            fixture_league_id = _as_int(league_obj.get('id') or league_obj.get('league_id'))
    if fixture_league_id is None:
        return True
    return fixture_league_id == league_id


def _extract_kickoff_utc(fixture: dict[str, Any]) -> datetime | None:
    candidates: list[Any] = [
        fixture.get('starting_at'),
        fixture.get('kickoff'),
        fixture.get('kickoff_at'),
        fixture.get('date'),
        fixture.get('startingAt'),
    ]
    time_block = fixture.get('time')
    if isinstance(time_block, dict):
        candidates.extend(
            [
                time_block.get('starting_at'),
                time_block.get('date_time'),
                time_block.get('datetime'),
                time_block.get('timestamp'),
            ]
        )
    for raw in candidates:
        parsed = _parse_datetime(raw)
        if parsed is not None:
            return parsed
    return None


def _extract_team_context(fixture: dict[str, Any]) -> tuple[str, str, int | None, int | None]:
    home_name = ''
    away_name = ''
    home_pid: int | None = None
    away_pid: int | None = None
    fallback_names: list[tuple[str, int | None]] = []

    for participant in _extract_relation_rows(fixture.get('participants')):
        name = _extract_team_name(participant)
        if not name:
            continue
        pid = _as_int(
            participant.get('id')
            or participant.get('participant_id')
            or participant.get('team_id')
        )
        location = _extract_location(participant)
        if location == 'home':
            home_name = home_name or name
            home_pid = home_pid if home_pid is not None else pid
        elif location == 'away':
            away_name = away_name or name
            away_pid = away_pid if away_pid is not None else pid
        else:
            fallback_names.append((name, pid))

    if not home_name and fallback_names:
        home_name, home_pid = fallback_names[0]
    if not away_name and len(fallback_names) > 1:
        away_name, away_pid = fallback_names[1]

    if not home_name:
        home_name = _extract_team_name(
            fixture.get('homeTeam') if isinstance(fixture.get('homeTeam'), dict) else {}
        ) or _extract_team_name(
            fixture.get('localteam') if isinstance(fixture.get('localteam'), dict) else {}
        ) or str(
            fixture.get('home_name') or fixture.get('localteam_name') or fixture.get('homeTeamName') or ''
        ).strip()
    if not away_name:
        away_name = _extract_team_name(
            fixture.get('awayTeam') if isinstance(fixture.get('awayTeam'), dict) else {}
        ) or _extract_team_name(
            fixture.get('visitorteam') if isinstance(fixture.get('visitorteam'), dict) else {}
        ) or str(
            fixture.get('away_name') or fixture.get('visitorteam_name') or fixture.get('awayTeamName') or ''
        ).strip()

    return home_name, away_name, home_pid, away_pid


def _extract_team_name(team: dict[str, Any]) -> str:
    if not isinstance(team, dict):
        return ''
    for key in ('name', 'short_name', 'display_name', 'shortCode', 'short_code'):
        value = team.get(key)
        if value:
            return str(value).strip()
    return ''


def _extract_location(value: dict[str, Any]) -> str | None:
    candidates = [
        value.get('location'),
        value.get('position'),
        value.get('side'),
    ]
    meta = value.get('meta')
    if isinstance(meta, dict):
        candidates.append(meta.get('location'))
        candidates.append(meta.get('position'))
    for raw in candidates:
        text = str(raw or '').strip().lower()
        if not text:
            continue
        if text in {'home', 'local', 'host'}:
            return 'home'
        if text in {'away', 'visitor', 'guest'}:
            return 'away'
    return None


def _extract_xg_pair(
    fixture: dict[str, Any],
    *,
    home_participant_id: int | None,
    away_participant_id: int | None,
) -> tuple[float, float] | None:
    direct = _extract_direct_xg_pair(fixture)
    if direct is not None:
        return direct

    for key in ('xgFixture', 'xg_fixture', 'xgfixture', 'xg', 'expected_goals', 'expectedGoals'):
        pair = _extract_xg_from_relation(
            fixture.get(key),
            home_participant_id=home_participant_id,
            away_participant_id=away_participant_id,
            force_xg=True,
        )
        if pair is not None:
            return pair

    for key in ('statistics', 'scores', 'stats'):
        pair = _extract_xg_from_relation(
            fixture.get(key),
            home_participant_id=home_participant_id,
            away_participant_id=away_participant_id,
            force_xg=False,
        )
        if pair is not None:
            return pair
    return None


def _extract_direct_xg_pair(value: Any) -> tuple[float, float] | None:
    if not isinstance(value, dict):
        return None
    key_pairs = (
        ('home_xg', 'away_xg'),
        ('xg_home', 'xg_away'),
        ('home_expected_goals', 'away_expected_goals'),
        ('expected_goals_home', 'expected_goals_away'),
        ('homeExpectedGoals', 'awayExpectedGoals'),
        ('home', 'away'),
        ('h', 'a'),
        ('localteam', 'visitorteam'),
        ('local', 'visitor'),
    )
    for home_key, away_key in key_pairs:
        home_val = _as_float(value.get(home_key))
        away_val = _as_float(value.get(away_key))
        if home_val is not None and away_val is not None:
            return home_val, away_val
    return None


def _extract_xg_from_relation(
    value: Any,
    *,
    home_participant_id: int | None,
    away_participant_id: int | None,
    force_xg: bool = False,
) -> tuple[float, float] | None:
    if value is None:
        return None

    if isinstance(value, dict):
        direct = _extract_direct_xg_pair(value)
        if direct is not None:
            return direct
        nested = value.get('data')
        if nested is not None:
            nested_pair = _extract_xg_from_relation(
                nested,
                home_participant_id=home_participant_id,
                away_participant_id=away_participant_id,
                force_xg=force_xg,
            )
            if nested_pair is not None:
                return nested_pair

    rows = _extract_relation_rows(value)
    if not rows:
        return None

    home_value: float | None = None
    away_value: float | None = None
    fallback: list[float] = []

    for row in rows:
        direct = _extract_direct_xg_pair(row)
        if direct is not None:
            return direct

        if not force_xg and not _row_looks_like_xg(row):
            continue

        numeric = _extract_numeric_value(row)
        if numeric is None:
            continue

        participant_id = _as_int(
            row.get('participant_id')
            or row.get('team_id')
            or row.get('participantId')
        )
        location = _extract_location(row)

        if participant_id is not None and participant_id == home_participant_id:
            home_value = numeric
            continue
        if participant_id is not None and participant_id == away_participant_id:
            away_value = numeric
            continue
        if location == 'home':
            home_value = numeric
            continue
        if location == 'away':
            away_value = numeric
            continue
        fallback.append(numeric)

    if home_value is None and fallback:
        home_value = fallback[0]
    if away_value is None and len(fallback) > 1:
        away_value = fallback[1]

    if home_value is None or away_value is None:
        return None
    return home_value, away_value


def _extract_relation_rows(value: Any) -> list[dict[str, Any]]:
    if isinstance(value, list):
        return [item for item in value if isinstance(item, dict)]
    if isinstance(value, dict):
        data = value.get('data')
        if isinstance(data, list):
            return [item for item in data if isinstance(item, dict)]
        rows = [item for item in value.values() if isinstance(item, dict)]
        if rows:
            return rows
    return []


def _row_looks_like_xg(row: dict[str, Any]) -> bool:
    xg_markers = ('xg', 'expected_goal', 'expected goals')
    candidate_values: list[str] = []
    for key in ('name', 'description', 'code', 'developer_name', 'type'):
        value = row.get(key)
        if value is not None:
            candidate_values.append(str(value))
    stat_type = row.get('type')
    if isinstance(stat_type, dict):
        for key in ('name', 'description', 'code', 'developer_name'):
            value = stat_type.get(key)
            if value is not None:
                candidate_values.append(str(value))
    if any(key in row for key in ('xg', 'home_xg', 'away_xg', 'expected_goals')):
        return True
    merged = ' '.join(candidate_values).strip().lower()
    if not merged:
        return False
    return any(marker in merged for marker in xg_markers)


def _extract_numeric_value(row: dict[str, Any]) -> float | None:
    for key in ('xg', 'expected_goals', 'value', 'data', 'score', 'stat'):
        value = row.get(key)
        if isinstance(value, dict):
            nested = _as_float(value.get('value') or value.get('data') or value.get('score'))
            if nested is not None:
                return nested
        numeric = _as_float(value)
        if numeric is not None:
            return numeric
    return None


def _parse_datetime(value: Any) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(float(value), tz=timezone.utc)
    if isinstance(value, dict):
        for key in ('date_time', 'datetime', 'date', 'starting_at', 'timestamp'):
            parsed = _parse_datetime(value.get(key))
            if parsed is not None:
                return parsed
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace('Z', '+00:00'))
        if parsed.tzinfo is None:
            return parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
    except ValueError:
        pass
    for fmt in ('%Y-%m-%d %H:%M:%S', '%Y-%m-%d'):
        try:
            parsed = datetime.strptime(text, fmt)
            return parsed.replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return None


def _as_float(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip()
    if not text:
        return None
    text = text.replace(',', '.')
    try:
        return float(text)
    except ValueError:
        return None


def _as_int(value: Any) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    text = str(value).strip()
    if not text:
        return None
    try:
        return int(text)
    except ValueError:
        return None
