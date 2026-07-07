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
_CORNERS_TOTALS_MARKET_KEYS = {'CORNERS_OU_9_5'}
_CARDS_TOTALS_MARKET_KEYS = {'CARDS_OU_4_5'}
_ODDSPAPI_SOCCER_SPORT_ID = 10
_DEFAULT_TOURNAMENT_TARGETS: dict[str, tuple[str, str]] = {
    'WC': ('international', 'fifa-world-cup'),
    'PD': ('spain', 'laliga'),
    'CL': ('international-clubs', 'uefa-champions-league'),
    'EPL': ('england', 'premier-league'),
}
_TOTALS_MARKET_ID_TO_LINE: dict[int, float] = {
    106: 0.5,
    108: 1.5,
    1010: 2.5,
    1012: 3.5,
    1014: 4.5,
}
_MATCH_RESULT_OUTCOME_MAP: dict[int, str] = {
    101: 'HOME',
    102: 'DRAW',
    103: 'AWAY',
}
_BTTS_OUTCOME_MAP: dict[int, str] = {
    104: 'YES',
    105: 'NO',
}
_DOUBLE_CHANCE_MARKET_ID = 101902
_DOUBLE_CHANCE_OUTCOME_MAP: dict[int, str] = {
    101902: 'HOME_DRAW',
    101903: 'HOME_AWAY',
    101904: 'DRAW_AWAY',
}
_CORNERS_TOTALS_MARKET_ID_TO_KEY: dict[int, tuple[str, float]] = {
    10803: ('CORNERS_OU_9_5', 9.5),
}
_CARDS_TOTALS_MARKET_ID_TO_KEY: dict[int, tuple[str, float]] = {
    10930: ('CARDS_OU_4_5', 4.5),
}


class OddsPapiProvider:
    """OddsPapi adapter with the same public surface as other odds providers."""

    def __init__(self, settings: Settings, rate_limiter: RateLimiter | None = None):
        self._base_url = _normalize_oddspapi_base_url(settings.ODDSPAPI_BASE_URL)
        self._api_key = settings.ODDSPAPI_KEY
        self._regions = str(settings.ODDSPAPI_REGIONS or 'eu').strip() or 'eu'
        self._competition_targets = {
            'WC': _normalize_tournament_target(
                str(settings.ODDSPAPI_SPORT_KEY_WC or 'international::fifa-world-cup').strip(),
                default=_DEFAULT_TOURNAMENT_TARGETS['WC'],
            ),
            'PD': _normalize_tournament_target(
                str(settings.ODDSPAPI_SPORT_KEY_PD or 'soccer_spain_la_liga').strip(),
                default=_DEFAULT_TOURNAMENT_TARGETS['PD'],
            ),
            'CL': _normalize_tournament_target(
                str(settings.ODDSPAPI_SPORT_KEY_CL or 'soccer_uefa_champs_league').strip(),
                default=_DEFAULT_TOURNAMENT_TARGETS['CL'],
            ),
            'EPL': _normalize_tournament_target(
                str(settings.ODDSPAPI_SPORT_KEY_EPL or 'england::premier-league').strip(),
                default=_DEFAULT_TOURNAMENT_TARGETS['EPL'],
            ),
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
        self._tournament_index: dict[str, dict[str, Any]] = {}
        self._odds_cache: dict[str, dict[str, Any] | list[Any]] = {}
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
            raise RuntimeError('ODDSPAPI_KEY is required to ingest odds from oddspapi.com.')

        if sport and sport.strip().lower() != 'football':
            return []

        self._event_index.clear()
        self._odds_cache.clear()
        events: list[OddsApiEvent] = []
        tournament_targets = self._configured_tournament_targets(competitions)
        tournaments = self._resolve_tournaments(tournament_targets)
        for competition_code, tournament in tournaments.items():
            raw_events = self._fetch_fixtures_payload(int(tournament['tournamentId']))
            for raw in raw_events:
                raw_event_id = raw.get('fixtureId') or raw.get('id') or raw.get('eventId') or raw.get('key')
                home = (
                    raw.get('participant1Name')
                    or raw.get('home_team')
                    or raw.get('homeTeam')
                    or raw.get('home_name')
                    or raw.get('home')
                    or raw.get('team_home')
                )
                away = (
                    raw.get('participant2Name')
                    or raw.get('away_team')
                    or raw.get('awayTeam')
                    or raw.get('away_name')
                    or raw.get('away')
                    or raw.get('team_away')
                )
                kickoff_raw = (
                    raw.get('startTime')
                    or raw.get('commence_time')
                    or raw.get('date')
                    or raw.get('kickoff')
                )
                if not raw_event_id or not home or not away or not kickoff_raw:
                    continue

                try:
                    kickoff = _parse_dt(kickoff_raw)
                except (TypeError, ValueError):
                    self._warnings.append('provider=oddspapi.com code=payload_error scope=events invalid_kickoff=1')
                    continue
                if date_from is not None and kickoff < date_from:
                    continue
                if date_to is not None and kickoff > date_to:
                    continue

                event_id = f'oddspapi:{raw_event_id}'
                league_name = str(
                    raw.get('tournamentName')
                    or raw.get('sport_title')
                    or raw.get('sport')
                    or raw.get('league')
                    or tournament.get('tournamentName')
                    or competition_code
                ).strip() or competition_code
                self._event_index[event_id] = {
                    'fixture_id': str(raw_event_id),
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
            raise RuntimeError('ODDSPAPI_KEY is required to ingest odds from oddspapi.com.')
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
        fetch_corners_totals = not requested or bool(requested & _CORNERS_TOTALS_MARKET_KEYS)
        fetch_cards_totals = not requested or bool(requested & _CARDS_TOTALS_MARKET_KEYS)
        if not (fetch_totals or fetch_h2h or fetch_btts or fetch_double_chance or fetch_corners_totals or fetch_cards_totals):
            return []

        event_meta = self._resolve_event_meta(event_id)
        if not event_meta:
            self._warnings.append(f'provider=oddspapi.com code=event_lookup_miss event_id={event_id}')
            return []

        payload = self._fetch_odds_payload(event_meta=event_meta)
        if payload is None:
            return []

        lines: list[OddsLine] = []
        requested_ou_lines = _requested_ou_lines(requested)
        for book in _iter_v4_bookmakers(payload):
            book_key = str(book.get('key') or '').strip().lower()
            book_title = str(book.get('title') or '').strip().lower()
            if not _bookmaker_matches(bookmaker, book_key=book_key, book_title=book_title):
                continue

            markets = book.get('markets')
            if not isinstance(markets, dict):
                continue
            for raw_market_id, market in markets.items():
                if not isinstance(market, dict):
                    continue
                try:
                    market_id = int(raw_market_id)
                except (TypeError, ValueError):
                    continue
                outcomes = market.get('outcomes')
                if not isinstance(outcomes, dict):
                    continue

                if fetch_h2h and market_id == 101:
                    for raw_outcome_id, outcome in outcomes.items():
                        try:
                            outcome_id = int(raw_outcome_id)
                        except (TypeError, ValueError):
                            continue
                        selection = _MATCH_RESULT_OUTCOME_MAP.get(outcome_id)
                        if selection is None:
                            continue
                        price, captured_at = _extract_v4_outcome_price(outcome)
                        if price is None:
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

                if fetch_btts and market_id == 104:
                    for raw_outcome_id, outcome in outcomes.items():
                        try:
                            outcome_id = int(raw_outcome_id)
                        except (TypeError, ValueError):
                            continue
                        selection = _BTTS_OUTCOME_MAP.get(outcome_id)
                        if selection is None:
                            continue
                        price, captured_at = _extract_v4_outcome_price(outcome)
                        if price is None:
                            continue
                        lines.append(
                            OddsLine(
                                bookmaker=bookmaker,
                                market_key='BTTS',
                                selection=selection,
                                line=0.0,
                                odds_decimal=price,
                                captured_at=captured_at,
                            )
                        )
                    continue

                if fetch_double_chance and market_id == _DOUBLE_CHANCE_MARKET_ID:
                    for raw_outcome_id, outcome in outcomes.items():
                        try:
                            outcome_id = int(raw_outcome_id)
                        except (TypeError, ValueError):
                            continue
                        selection = _DOUBLE_CHANCE_OUTCOME_MAP.get(outcome_id)
                        if selection is None:
                            continue
                        price, captured_at = _extract_v4_outcome_price(outcome)
                        if price is None:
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
                    continue

                if fetch_totals and market_id in _TOTALS_MARKET_ID_TO_LINE:
                    line_val = _TOTALS_MARKET_ID_TO_LINE[market_id]
                    if requested_ou_lines and line_val not in requested_ou_lines:
                        continue
                    over_outcome = outcomes.get(str(market_id))
                    under_outcome = outcomes.get(str(market_id + 1))
                    over, over_ts = _extract_v4_outcome_price(over_outcome)
                    under, under_ts = _extract_v4_outcome_price(under_outcome)
                    if over is None or under is None:
                        continue
                    market_name = f'OU_{str(line_val).replace(".", "_")}'
                    captured_at = max(over_ts, under_ts)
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

                if fetch_corners_totals and market_id in _CORNERS_TOTALS_MARKET_ID_TO_KEY:
                    market_name, line_val = _CORNERS_TOTALS_MARKET_ID_TO_KEY[market_id]
                    over_outcome = outcomes.get(str(market_id))
                    under_outcome = outcomes.get(str(market_id + 1))
                    over, over_ts = _extract_v4_outcome_price(over_outcome)
                    under, under_ts = _extract_v4_outcome_price(under_outcome)
                    if over is None or under is None:
                        continue
                    captured_at = max(over_ts, under_ts)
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

                if fetch_cards_totals and market_id in _CARDS_TOTALS_MARKET_ID_TO_KEY:
                    market_name, line_val = _CARDS_TOTALS_MARKET_ID_TO_KEY[market_id]
                    over_outcome = outcomes.get(str(market_id))
                    under_outcome = outcomes.get(str(market_id + 1))
                    over, over_ts = _extract_v4_outcome_price(over_outcome)
                    under, under_ts = _extract_v4_outcome_price(under_outcome)
                    if over is None or under is None:
                        continue
                    captured_at = max(over_ts, under_ts)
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

        return lines

    def consume_warnings(self) -> list[str]:
        warnings = self._warnings[:]
        self._warnings.clear()
        return warnings

    def _configured_tournament_targets(self, competitions: set[str] | None = None) -> dict[str, tuple[str, str]]:
        targets: dict[str, tuple[str, str]] = {}
        allowed_competitions: set[str] | None = None
        if competitions:
            allowed_competitions = {str(item).strip().upper() for item in competitions if str(item).strip()}

        source_items = self._competition_targets.items()
        if allowed_competitions is not None:
            source_items = [(code, target) for code, target in source_items if code in allowed_competitions]
        for code, target in source_items:
            targets[code] = target
        return targets

    def _resolve_event_meta(self, event_id: str) -> dict[str, str] | None:
        meta = self._event_index.get(event_id)
        if meta:
            return meta
        if not event_id.startswith('oddspapi:'):
            return None
        fixture_id = event_id[len('oddspapi:'):].strip()
        if not fixture_id:
            return None
        return {
            'fixture_id': fixture_id,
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
                    f'provider=oddspapi.com code=rate_limit_reset elapsed_seconds={elapsed:.0f}'
                )

    def _resolve_tournaments(
        self,
        tournament_targets: dict[str, tuple[str, str]],
    ) -> dict[str, dict[str, Any]]:
        if not tournament_targets:
            return {}
        if not self._tournament_index:
            payload = self._request_json(
                url=f'{self._base_url}/tournaments',
                params={'sportId': _ODDSPAPI_SOCCER_SPORT_ID},
                scope='tournaments sport=soccer',
            )
            rows = _extract_list(payload, keys=('data', 'tournaments')) if payload is not None else []
            self._tournament_index = {
                f"{str(row.get('categorySlug') or '').strip().lower()}::{str(row.get('tournamentSlug') or '').strip().lower()}": row
                for row in rows
                if isinstance(row, dict)
            }

        resolved: dict[str, dict[str, Any]] = {}
        for competition_code, target in tournament_targets.items():
            category_slug, tournament_slug = target
            key = f'{category_slug}::{tournament_slug}'
            row = self._tournament_index.get(key)
            if row is None:
                self._warnings.append(
                    f'provider=oddspapi.com code=tournament_not_found competition={competition_code} category={category_slug} tournament={tournament_slug}'
                )
                continue
            resolved[competition_code] = row
        return resolved

    def _fetch_fixtures_payload(self, tournament_id: int) -> list[dict[str, Any]]:
        payload = self._request_json(
            url=f'{self._base_url}/fixtures',
            params={'tournamentId': tournament_id},
            scope=f'fixtures tournament={tournament_id}',
        )
        if payload is None:
            return []
        return _extract_list(payload, keys=('data', 'fixtures'))

    def _fetch_odds_payload(
        self,
        *,
        event_meta: dict[str, str],
    ) -> dict[str, Any] | list[Any] | None:
        fixture_id = event_meta.get('fixture_id', '').strip()
        if not fixture_id:
            return None
        cached = self._odds_cache.get(fixture_id)
        if cached is not None:
            return cached
        payload = self._request_json(
            url=f'{self._base_url}/odds',
            params={'fixtureId': fixture_id},
            scope=f'odds fixture={fixture_id}',
        )
        if payload is not None:
            self._odds_cache[fixture_id] = payload
        return payload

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
                f'provider=oddspapi.com code=circuit_open scope={scope} failures={self._consecutive_failures}'
            )
            return None
        if self._consecutive_failures >= self._cb_threshold and not self.circuit_open:
            self._warnings.append(
                f'provider=oddspapi.com code=circuit_half_open scope={scope} failures={self._consecutive_failures}'
            )
            self._consecutive_failures = 0

        auth_params = dict(params)
        auth_params.setdefault('apiKey', self._api_key)
        auth_params.setdefault('api_key', self._api_key)
        headers = {
            'X-API-Key': str(self._api_key),
            'Authorization': f'Bearer {self._api_key}',
        }

        for attempt in range(self._max_retries + 1):
            if self._rate_limiter:
                self._rate_limiter.wait()
            try:
                with httpx.Client(timeout=self._timeout) as client:
                    response = client.get(url, params=auth_params, headers=headers)
                    response.raise_for_status()
                    payload = response.json()
                    if not isinstance(payload, (dict, list)):
                        self._warnings.append(
                            f'provider=oddspapi.com code=payload_error scope={scope} attempts={attempt + 1}'
                        )
                        return None
                    self._consecutive_failures = 0
                    return payload
            except httpx.HTTPStatusError as exc:
                status = exc.response.status_code if exc.response is not None else 0
                if status in (401, 403):
                    self._auth_failed = True
                    self._warnings.append(
                        f'provider=oddspapi.com code=http_{status} scope=auth disabled=1'
                    )
                    return None
                if status == 429:
                    self.rate_limited = True
                    self._rate_limited_at = time.monotonic()
                    self._warnings.append(
                        f'provider=oddspapi.com code=http_429 scope={scope} attempts={attempt + 1}'
                    )
                    return None
                retryable = status >= 500
                if retryable and attempt < self._max_retries:
                    self._warnings.append(
                        f'provider=oddspapi.com code=http_{status} scope={scope} retry={attempt + 1}'
                    )
                    self._sleep_backoff(attempt)
                    continue
                self._warnings.append(
                    f'provider=oddspapi.com code=http_{status} scope={scope} attempts={attempt + 1}'
                )
                self._consecutive_failures += 1
                if self._consecutive_failures >= self._cb_threshold:
                    self._circuit_open_until = time.monotonic() + self._cb_cooldown
                return None
            except httpx.RequestError as exc:
                if attempt < self._max_retries:
                    self._warnings.append(
                        f'provider=oddspapi.com code=request_error type={exc.__class__.__name__} '
                        f'scope={scope} retry={attempt + 1}'
                    )
                    self._sleep_backoff(attempt)
                    continue
                self._warnings.append(
                    f'provider=oddspapi.com code=request_error type={exc.__class__.__name__} '
                    f'scope={scope} attempts={attempt + 1}'
                )
                self._consecutive_failures += 1
                if self._consecutive_failures >= self._cb_threshold:
                    self._circuit_open_until = time.monotonic() + self._cb_cooldown
                return None
            except ValueError:
                self._warnings.append(
                    f'provider=oddspapi.com code=payload_error scope={scope} attempts={attempt + 1}'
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
    if isinstance(bookmakers, dict):
        normalized: list[dict[str, Any]] = []
        for key, item in bookmakers.items():
            key_text = str(key).strip()
            if isinstance(item, list):
                normalized.append({'key': key_text, 'title': key_text, 'markets': item})
            elif isinstance(item, dict):
                merged = dict(item)
                merged.setdefault('key', key_text)
                merged.setdefault('title', key_text)
                normalized.append(merged)
        return normalized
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


def _normalize_oddspapi_base_url(raw_base_url: str) -> str:
    clean = str(raw_base_url or 'https://api.oddspapi.io').strip().rstrip('/')
    for suffix in ('/v1', '/v4', '/v5'):
        if clean.endswith(suffix):
            return clean[: -len(suffix)] + '/v4'
    return clean + '/v4'


def _normalize_tournament_target(
    raw_value: str,
    *,
    default: tuple[str, str],
) -> tuple[str, str]:
    clean = str(raw_value or '').strip().lower()
    if not clean:
        return default
    normalized = clean.replace('-', '_')
    mapping = {
        'soccer_spain_la_liga': ('spain', 'laliga'),
        'laliga': ('spain', 'laliga'),
        'la_liga': ('spain', 'laliga'),
        'soccer_uefa_champs_league': ('international-clubs', 'uefa-champions-league'),
        'uefa_champions_league': ('international-clubs', 'uefa-champions-league'),
        'uefa-champions-league': ('international-clubs', 'uefa-champions-league'),
        'soccer_epl': ('england', 'premier-league'),
        'english_premier_league': ('england', 'premier-league'),
        'premier_league': ('england', 'premier-league'),
    }
    if '::' in clean:
        category_slug, tournament_slug = clean.split('::', 1)
        if category_slug and tournament_slug:
            return category_slug.strip(), tournament_slug.strip()
    return mapping.get(normalized, default)


def _iter_v4_bookmakers(payload: dict[str, Any] | list[Any]) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return []
    bookmakers = payload.get('bookmakerOdds')
    if not isinstance(bookmakers, dict):
        return []
    normalized: list[dict[str, Any]] = []
    for slug, item in bookmakers.items():
        if not isinstance(item, dict):
            continue
        merged = dict(item)
        merged.setdefault('key', str(slug).strip())
        merged.setdefault('title', str(slug).strip())
        normalized.append(merged)
    return normalized


def _extract_v4_outcome_price(outcome: Any) -> tuple[float | None, datetime]:
    fallback = datetime.now(timezone.utc)
    if not isinstance(outcome, dict):
        return None, fallback

    direct_price = _as_float(outcome.get('price') or outcome.get('odds'))
    direct_ts = _parse_timestamp(outcome.get('changedAt') or outcome.get('updatedAt'))
    if direct_price is not None:
        return direct_price, direct_ts

    players = outcome.get('players')
    entries: list[dict[str, Any]] = []
    if isinstance(players, dict):
        entries = [entry for entry in players.values() if isinstance(entry, dict)]
    elif isinstance(players, list):
        entries = [entry for entry in players if isinstance(entry, dict)]

    best_price: float | None = None
    best_ts = fallback
    for entry in entries:
        if entry.get('active') is False:
            continue
        price = _as_float(entry.get('price') or entry.get('odds'))
        if price is None:
            continue
        changed_at = _parse_timestamp(entry.get('changedAt') or entry.get('updatedAt'))
        if best_price is None or price > best_price:
            best_price = price
        if changed_at > best_ts:
            best_ts = changed_at

    return best_price, best_ts


def _bookmaker_matches(requested_bookmaker: str, *, book_key: str, book_title: str) -> bool:
    requested = requested_bookmaker.strip().lower()
    if not requested:
        return False
    bk = book_key.strip().lower()
    bt = book_title.strip().lower()
    if requested == 'betfair':
        return bk in ('betfair', 'betfair_es', 'betfair.es', 'betfair-spb', 'betfair-ex', 'betfair.it') or 'betfair' in bt
    if requested == 'stake':
        return bk == 'stake' or bt in ('stake', 'stake.com')
    if requested == 'winamax_es':
        return bk in ('winamax', 'winamax_es', 'winamax.es') or bt in ('winamax es', 'winamax.es')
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
