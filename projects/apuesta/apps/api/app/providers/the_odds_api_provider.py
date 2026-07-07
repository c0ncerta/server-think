from __future__ import annotations

import random
from datetime import datetime, timezone
import time
from typing import Any

import httpx

from app.core.rate_limiter import RateLimiter
from app.core.settings import Settings
from app.providers.odds_api_io_provider import OddsApiEvent, OddsLine
from app.services.mapping_service import canonical_team_name

_RATE_LIMIT_COOLDOWN_SECONDS = 300.0  # 5 minutes
_TOTALS_MARKET_KEYS = {'OU_0_5', 'OU_1_5', 'OU_2_5', 'OU_3_5', 'OU_4_5'}
_H2H_MARKET_KEYS = {'MATCH_RESULT'}
_BTTS_MARKET_KEYS = {'BTTS'}
_DOUBLE_CHANCE_MARKET_KEYS = {'DOUBLE_CHANCE'}


class TheOddsApiProvider:
    def __init__(self, settings: Settings, rate_limiter: RateLimiter | None = None):
        self._base_url = settings.THE_ODDS_API_BASE_URL.rstrip('/')
        self._api_key = settings.THE_ODDS_API_KEY
        self._regions = str(settings.THE_ODDS_API_REGIONS or 'eu').strip() or 'eu'
        self._sport_keys = {
            'WC': str(settings.THE_ODDS_API_SPORT_KEY_WC or 'soccer_fifa_world_cup').strip(),
            'PD': str(settings.THE_ODDS_API_SPORT_KEY_PD or 'soccer_spain_la_liga').strip(),
            'CL': str(settings.THE_ODDS_API_SPORT_KEY_CL or 'soccer_uefa_champs_league').strip(),
            'EPL': str(settings.THE_ODDS_API_SPORT_KEY_EPL or 'soccer_epl').strip(),
        }
        self._timeout = settings.REQUEST_TIMEOUT_SECONDS
        self._max_retries = max(0, int(settings.PROVIDER_HTTP_MAX_RETRIES))
        self._retry_backoff = max(0.0, float(settings.PROVIDER_HTTP_RETRY_BACKOFF_SECONDS))
        self._rate_limiter = rate_limiter
        self.rate_limited = False
        self._rate_limited_at: float = 0.0
        self._warnings: list[str] = []
        self._cb_threshold = max(1, int(settings.PROVIDER_CIRCUIT_BREAKER_THRESHOLD))
        self._cb_cooldown = max(0.0, float(settings.PROVIDER_CIRCUIT_BREAKER_COOLDOWN))
        self._consecutive_failures: int = 0
        self._circuit_open_until: float = 0.0
        self._event_index: dict[str, dict[str, str]] = {}
        self._auth_failed: bool = False

    @property
    def circuit_open(self) -> bool:
        if self._consecutive_failures < self._cb_threshold:
            return False
        return time.monotonic() < self._circuit_open_until

    @property
    def consecutive_failures(self) -> int:
        return self._consecutive_failures

    def fetch_events(
        self,
        *,
        sport: str = 'football',
        limit: int = 500,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        competitions: set[str] | None = None,
    ) -> list[OddsApiEvent]:
        if not self._api_key:
            raise RuntimeError('THE_ODDS_API_KEY is required to ingest odds from the-odds-api.')

        if sport and sport.strip().lower() != 'football':
            return []

        self._event_index.clear()
        events: list[OddsApiEvent] = []

        for sport_key in self._configured_sport_keys(competitions):
            params: dict[str, Any] = {
                'apiKey': self._api_key,
                'dateFormat': 'iso',
            }
            if date_from:
                params['commenceTimeFrom'] = _format_api_datetime(date_from)

            url = f'{self._base_url}/sports/{sport_key}/events'
            payload = self._request_json(url=url, params=params, scope=f'events sport={sport_key}')
            if payload is None:
                continue

            raw_events = _extract_list(payload, keys=('data',))
            for raw in raw_events:
                raw_event_id = raw.get('id') or raw.get('eventId') or raw.get('key')
                home = raw.get('home_team') or raw.get('homeTeam') or raw.get('home_name') or raw.get('home')
                away = raw.get('away_team') or raw.get('awayTeam') or raw.get('away_name') or raw.get('away')
                kickoff_raw = raw.get('commence_time') or raw.get('startTime') or raw.get('date')
                if not raw_event_id or not home or not away or not kickoff_raw:
                    continue

                try:
                    kickoff = _parse_dt(kickoff_raw)
                except (TypeError, ValueError):
                    self._warnings.append('provider=the-odds-api.com code=payload_error scope=events invalid_kickoff=1')
                    continue
                if date_to is not None and kickoff > date_to:
                    continue

                event_id = f'{sport_key}:{raw_event_id}'
                league_name = str(raw.get('sport_title') or raw.get('sport') or sport_key).strip() or sport_key
                self._event_index[event_id] = {
                    'sport_key': sport_key,
                    'raw_event_id': str(raw_event_id),
                    'home_team_name': str(home).strip(),
                    'away_team_name': str(away).strip(),
                }
                events.append(
                    OddsApiEvent(
                        event_id=event_id,
                        home_team_name=str(home).strip(),
                        away_team_name=str(away).strip(),
                        kickoff_utc=kickoff,
                        league_name=league_name,
                    )
                )

        events.sort(key=lambda item: item.kickoff_utc)
        if limit > 0:
            return events[:limit]
        return events

    def fetch_all_odds_for_event(
        self,
        event_id: str,
        bookmaker: str = 'stake',
        requested_market_keys: set[str] | None = None,
    ) -> list[OddsLine]:
        if not self._api_key:
            raise RuntimeError('THE_ODDS_API_KEY is required to ingest odds from the-odds-api.')
        if self.rate_limited:
            return []

        requested = {
            str(market).strip().upper()
            for market in (requested_market_keys or set())
            if str(market).strip()
        }
        fetch_totals = not requested or bool(requested & _TOTALS_MARKET_KEYS)
        fetch_h2h = not requested or bool(requested & _H2H_MARKET_KEYS)
        fetch_btts = not requested or bool(requested & _BTTS_MARKET_KEYS)
        fetch_double_chance = not requested or bool(requested & _DOUBLE_CHANCE_MARKET_KEYS)
        if not (fetch_totals or fetch_h2h or fetch_btts or fetch_double_chance):
            return []

        event_meta = self._resolve_event_meta(event_id)
        if not event_meta:
            self._warnings.append(f'provider=the-odds-api.com code=event_lookup_miss event_id={event_id}')
            return []

        market_params: list[str] = []
        if fetch_h2h:
            market_params.append('h2h')
        if fetch_totals:
            market_params.append('totals')
        if fetch_btts:
            market_params.append('btts')
        if fetch_double_chance:
            market_params.append('double_chance')

        params: dict[str, Any] = {
            'apiKey': self._api_key,
            'regions': self._regions,
            'markets': ','.join(market_params),
            'oddsFormat': 'decimal',
            'dateFormat': 'iso',
        }
        url = f'{self._base_url}/sports/{event_meta["sport_key"]}/events/{event_meta["raw_event_id"]}/odds'
        payload = self._request_json(
            url=url,
            params=params,
            scope=f'odds sport={event_meta["sport_key"]} event={event_meta["raw_event_id"]}',
        )
        if payload is None:
            return []

        lines: list[OddsLine] = []
        requested_ou_lines = _requested_ou_lines(requested)
        for book in _iter_bookmakers(payload):
            book_key = str(book.get('key') or '').strip().lower()
            book_title = str(book.get('title') or '').strip().lower()
            if not _bookmaker_matches(bookmaker, book_key=book_key, book_title=book_title):
                continue

            markets = book.get('markets')
            if not isinstance(markets, list):
                continue
            for market in markets:
                if not isinstance(market, dict):
                    continue
                market_key = str(market.get('key') or market.get('name') or '').strip().lower()
                outcomes = market.get('outcomes')
                if not isinstance(outcomes, list):
                    continue
                captured_at = _parse_timestamp(
                    market.get('last_update') or book.get('last_update') or payload.get('commence_time')
                )

                if fetch_h2h and market_key == 'h2h':
                    for outcome in outcomes:
                        if not isinstance(outcome, dict):
                            continue
                        price = _as_float(outcome.get('price'))
                        if price is None:
                            continue
                        name = str(outcome.get('name') or '').strip()
                        selection = _to_h2h_selection(
                            name,
                            home_team_name=event_meta['home_team_name'],
                            away_team_name=event_meta['away_team_name'],
                        )
                        if selection is None:
                            continue
                        lines.append(
                            OddsLine(
                                bookmaker=bookmaker,
                                market_key='MATCH_RESULT',
                                selection=selection,
                                line=0.0,
                                odds_decimal=price,
                                captured_at=captured_at,
                            )
                        )
                    continue

                if fetch_totals and market_key == 'totals':
                    totals_by_line: dict[float, dict[str, float]] = {}
                    for outcome in outcomes:
                        if not isinstance(outcome, dict):
                            continue
                        name = str(outcome.get('name') or '').strip().lower()
                        point = _as_float(outcome.get('point'))
                        price = _as_float(outcome.get('price'))
                        if point is None or price is None:
                            continue
                        if requested_ou_lines and point not in requested_ou_lines:
                            continue
                        if not requested_ou_lines and point not in {0.5, 1.5, 2.5, 3.5, 4.5}:
                            continue
                        slot = totals_by_line.setdefault(point, {})
                        if 'over' in name:
                            slot['OVER'] = price
                        elif 'under' in name:
                            slot['UNDER'] = price
                    for line_val, entry in totals_by_line.items():
                        over = entry.get('OVER')
                        under = entry.get('UNDER')
                        if over is None or under is None:
                            continue
                        market_name = f'OU_{str(line_val).replace(".", "_")}'
                        lines.append(
                            OddsLine(
                                bookmaker=bookmaker,
                                market_key=market_name,
                                selection='OVER',
                                line=line_val,
                                odds_decimal=over,
                                captured_at=captured_at,
                            )
                        )
                        lines.append(
                            OddsLine(
                                bookmaker=bookmaker,
                                market_key=market_name,
                                selection='UNDER',
                                line=line_val,
                                odds_decimal=under,
                                captured_at=captured_at,
                            )
                        )
                    continue

                if fetch_btts and market_key == 'btts':
                    for outcome in outcomes:
                        if not isinstance(outcome, dict):
                            continue
                        price = _as_float(outcome.get('price'))
                        if price is None:
                            continue
                        name = str(outcome.get('name') or '').strip().lower()
                        if name in {'yes', 'true', 'si'}:
                            lines.append(
                                OddsLine(
                                    bookmaker=bookmaker,
                                    market_key='BTTS',
                                    selection='YES',
                                    line=0.0,
                                    odds_decimal=price,
                                    captured_at=captured_at,
                                )
                            )
                        elif name in {'no', 'false'}:
                            lines.append(
                                OddsLine(
                                    bookmaker=bookmaker,
                                    market_key='BTTS',
                                    selection='NO',
                                    line=0.0,
                                    odds_decimal=price,
                                    captured_at=captured_at,
                                )
                            )

                if fetch_double_chance and market_key == 'double_chance':
                    for outcome in outcomes:
                        if not isinstance(outcome, dict):
                            continue
                        price = _as_float(outcome.get('price'))
                        if price is None:
                            continue
                        selection = _to_double_chance_selection(
                            str(outcome.get('name') or '').strip(),
                            home_team_name=event_meta['home_team_name'],
                            away_team_name=event_meta['away_team_name'],
                        )
                        if selection is None:
                            continue
                        lines.append(
                            OddsLine(
                                bookmaker=bookmaker,
                                market_key='DOUBLE_CHANCE',
                                selection=selection,
                                line=0.0,
                                odds_decimal=price,
                                captured_at=captured_at,
                            )
                        )

        return lines

    def consume_warnings(self) -> list[str]:
        warnings = self._warnings[:]
        self._warnings.clear()
        return warnings

    def _configured_sport_keys(self, competitions: set[str] | None = None) -> list[str]:
        keys: list[str] = []
        seen: set[str] = set()
        allowed_competitions: set[str] | None = None
        if competitions:
            allowed_competitions = {str(item).strip().upper() for item in competitions if str(item).strip()}

        source_items = (
            self._sport_keys.items()
            if allowed_competitions is None
            else [(code, key) for code, key in self._sport_keys.items() if code in allowed_competitions]
        )
        for _, key in source_items:
            clean = key.strip()
            if not clean or clean in seen:
                continue
            seen.add(clean)
            keys.append(clean)
        return keys

    def _resolve_event_meta(self, event_id: str) -> dict[str, str] | None:
        meta = self._event_index.get(event_id)
        if meta:
            return meta
        if ':' not in event_id:
            return None
        sport_key, raw_event_id = event_id.split(':', 1)
        if not sport_key.strip() or not raw_event_id.strip():
            return None
        return {
            'sport_key': sport_key.strip(),
            'raw_event_id': raw_event_id.strip(),
            'home_team_name': '',
            'away_team_name': '',
        }

    def _check_rate_limit_cooldown(self) -> None:
        if self.rate_limited and self._rate_limited_at > 0:
            elapsed = time.monotonic() - self._rate_limited_at
            if elapsed >= _RATE_LIMIT_COOLDOWN_SECONDS:
                self.rate_limited = False
                self._rate_limited_at = 0.0
                self._warnings.append(
                    f'provider=the-odds-api.com code=rate_limit_reset elapsed_seconds={elapsed:.0f}'
                )

    def _request_json(
        self,
        *,
        url: str,
        params: dict[str, Any],
        scope: str,
    ) -> dict[str, Any] | list[Any] | None:
        self._check_rate_limit_cooldown()
        if self._auth_failed:
            return None
        if self.rate_limited:
            return None
        if self.circuit_open:
            self._warnings.append(
                f'provider=the-odds-api.com code=circuit_open scope={scope} failures={self._consecutive_failures}'
            )
            return None
        if self._consecutive_failures >= self._cb_threshold and not self.circuit_open:
            self._warnings.append(
                f'provider=the-odds-api.com code=circuit_half_open scope={scope} failures={self._consecutive_failures}'
            )
            self._consecutive_failures = 0

        for attempt in range(self._max_retries + 1):
            if self._rate_limiter:
                self._rate_limiter.wait()
            try:
                with httpx.Client(timeout=self._timeout) as client:
                    response = client.get(url, params=params)
                    response.raise_for_status()
                    payload = response.json()
                    if not isinstance(payload, (dict, list)):
                        self._warnings.append(
                            f'provider=the-odds-api.com code=payload_error scope={scope} attempts={attempt + 1}'
                        )
                        return None
                    self._consecutive_failures = 0
                    return payload
            except httpx.HTTPStatusError as exc:
                status = exc.response.status_code if exc.response is not None else 0
                if status in (401, 403):
                    self._auth_failed = True
                    self._warnings.append(
                        f'provider=the-odds-api.com code=http_{status} scope=auth disabled=1'
                    )
                    return None
                if status == 429:
                    self.rate_limited = True
                    self._rate_limited_at = time.monotonic()
                    self._warnings.append(
                        f'provider=the-odds-api.com code=http_429 scope={scope} attempts={attempt + 1}'
                    )
                    return None
                retryable = status >= 500
                if retryable and attempt < self._max_retries:
                    self._warnings.append(
                        f'provider=the-odds-api.com code=http_{status} scope={scope} retry={attempt + 1}'
                    )
                    self._sleep_backoff(attempt)
                    continue
                self._warnings.append(
                    f'provider=the-odds-api.com code=http_{status} scope={scope} attempts={attempt + 1}'
                )
                self._consecutive_failures += 1
                if self._consecutive_failures >= self._cb_threshold:
                    self._circuit_open_until = time.monotonic() + self._cb_cooldown
                return None
            except httpx.RequestError as exc:
                if attempt < self._max_retries:
                    self._warnings.append(
                        f'provider=the-odds-api.com code=request_error type={exc.__class__.__name__} '
                        f'scope={scope} retry={attempt + 1}'
                    )
                    self._sleep_backoff(attempt)
                    continue
                self._warnings.append(
                    f'provider=the-odds-api.com code=request_error type={exc.__class__.__name__} '
                    f'scope={scope} attempts={attempt + 1}'
                )
                self._consecutive_failures += 1
                if self._consecutive_failures >= self._cb_threshold:
                    self._circuit_open_until = time.monotonic() + self._cb_cooldown
                return None
            except ValueError:
                self._warnings.append(
                    f'provider=the-odds-api.com code=payload_error scope={scope} attempts={attempt + 1}'
                )
                return None
        return None

    def _sleep_backoff(self, attempt: int) -> None:
        if self._retry_backoff <= 0:
            return
        base = self._retry_backoff * (2 ** attempt)
        jitter = base * (0.5 + random.random() * 0.5)
        time.sleep(jitter)


def _extract_list(payload: Any, *, keys: tuple[str, ...]) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if not isinstance(payload, dict):
        return []
    for key in keys:
        value = payload.get(key)
        if isinstance(value, list):
            return [item for item in value if isinstance(item, dict)]
    return []


def _iter_bookmakers(payload: dict[str, Any] | list[Any]) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return []
    bookmakers = payload.get('bookmakers')
    if isinstance(bookmakers, list):
        return [item for item in bookmakers if isinstance(item, dict)]
    data = payload.get('data')
    if isinstance(data, dict):
        nested = data.get('bookmakers')
        if isinstance(nested, list):
            return [item for item in nested if isinstance(item, dict)]
    return []


def _parse_dt(value: Any) -> datetime:
    if isinstance(value, datetime):
        return value.astimezone(timezone.utc) if value.tzinfo else value.replace(tzinfo=timezone.utc)
    parsed = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
    return parsed.astimezone(timezone.utc) if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _format_api_datetime(value: datetime) -> str:
    dt = value.astimezone(timezone.utc) if value.tzinfo else value.replace(tzinfo=timezone.utc)
    return dt.strftime('%Y-%m-%dT%H:%M:%SZ')


def _parse_timestamp(value: Any) -> datetime:
    if value is None:
        return datetime.now(timezone.utc)
    try:
        return _parse_dt(value)
    except (TypeError, ValueError):
        return datetime.now(timezone.utc)


def _as_float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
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


def _requested_ou_lines(requested_market_keys: set[str]) -> set[float]:
    lines: set[float] = set()
    for key in requested_market_keys:
        if not key.startswith('OU_'):
            continue
        raw = key.replace('OU_', '').replace('_', '.')
        try:
            lines.add(float(raw))
        except ValueError:
            continue
    return lines


def _bookmaker_matches(requested_bookmaker: str, *, book_key: str, book_title: str) -> bool:
    """Match bookmaker by key or title.

    Uses exact match per bookmaker to avoid mixing data from similarly-named
    sources (e.g. "betfair" sportsbook vs "betfairexchange").
    """
    requested = requested_bookmaker.strip().lower()
    if not requested:
        return False
    bk = book_key.strip().lower()
    bt = book_title.strip().lower()
    if requested == 'betfair':
        return bk in ('betfair', 'betfair_es') or bt in ('betfair', 'betfair es')
    if requested == 'stake':
        return bk == 'stake' or bt == 'stake'
    if requested == 'winamax_es':
        return bk in ('winamax', 'winamax_es') or 'winamax' in bt
    return requested == bk or requested == bt


def _to_h2h_selection(
    outcome_name: str,
    *,
    home_team_name: str,
    away_team_name: str,
) -> str | None:
    clean = outcome_name.strip().lower()
    if clean in {'draw', 'x', 'tie'}:
        return 'DRAW'
    if clean in {'home', '1', 'home team'}:
        return 'HOME'
    if clean in {'away', '2', 'away team'}:
        return 'AWAY'

    outcome_canonical = canonical_team_name(outcome_name)
    if outcome_canonical and outcome_canonical == canonical_team_name(home_team_name):
        return 'HOME'
    if outcome_canonical and outcome_canonical == canonical_team_name(away_team_name):
        return 'AWAY'
    return None


def _to_double_chance_selection(
    outcome_name: str,
    *,
    home_team_name: str,
    away_team_name: str,
) -> str | None:
    clean = outcome_name.strip().lower()
    home = canonical_team_name(home_team_name)
    away = canonical_team_name(away_team_name)

    if clean in {'1x', 'home or draw', 'draw or home'}:
        return 'HOME_DRAW'
    if clean in {'x2', 'away or draw', 'draw or away'}:
        return 'DRAW_AWAY'
    if clean in {'12', 'home or away', 'away or home'}:
        return 'HOME_AWAY'

    normalized = canonical_team_name(clean.replace(' or ', ' '))
    if home and away:
        if home in normalized and 'draw' in clean:
            return 'HOME_DRAW'
        if away in normalized and 'draw' in clean:
            return 'DRAW_AWAY'
        if home in normalized and away in normalized:
            return 'HOME_AWAY'
    return None
