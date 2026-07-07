from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import datetime, timezone
import time
from typing import Any

import httpx

from app.core.rate_limiter import RateLimiter
from app.core.settings import Settings

# Time in seconds before auto-resetting the rate_limited flag.
_RATE_LIMIT_COOLDOWN_SECONDS = 300.0  # 5 minutes
_TOTALS_MARKET_KEYS = {'OU_0_5', 'OU_1_5', 'OU_2_5', 'OU_3_5', 'OU_4_5'}
_H2H_MARKET_KEYS = {'MATCH_RESULT'}
_BTTS_MARKET_KEYS = {'BTTS'}
_DOUBLE_CHANCE_MARKET_KEYS = {'DOUBLE_CHANCE'}


@dataclass(slots=True)
class OddsApiEvent:
    event_id: str
    home_team_name: str
    away_team_name: str
    kickoff_utc: datetime
    league_name: str | None


@dataclass(slots=True)
class OddsOu25:
    bookmaker: str
    odd_over: float
    odd_under: float
    captured_at: datetime


@dataclass(slots=True)
class OddsLine:
    """Generic odds line for any market."""
    bookmaker: str
    market_key: str  # OU_1_5, OU_2_5, OU_3_5, MATCH_RESULT, BTTS
    selection: str   # OVER, UNDER, HOME, DRAW, AWAY, YES, NO, HOME_DRAW, DRAW_AWAY, HOME_AWAY
    line: float      # 1.5, 2.5, 3.5 for OU; 0 for other markets
    odds_decimal: float
    captured_at: datetime


@dataclass(slots=True)
class OddsApiMarketAudit:
    event_id: str
    bookmaker: str
    market: str
    status: str


class OddsApiIOProvider:
    def __init__(self, settings: Settings, rate_limiter: RateLimiter | None = None):
        self._base_url = settings.ODDS_API_IO_BASE_URL.rstrip('/')
        self._api_key = settings.ODDS_API_IO_KEY
        self._timeout = settings.REQUEST_TIMEOUT_SECONDS
        self._max_retries = max(0, int(settings.PROVIDER_HTTP_MAX_RETRIES))
        self._retry_backoff = max(0.0, float(settings.PROVIDER_HTTP_RETRY_BACKOFF_SECONDS))
        self._rate_limiter = rate_limiter
        self.rate_limited = False  # set to True when a 429 is received
        self._rate_limited_at: float = 0.0  # monotonic timestamp of last 429
        self._warnings: list[str] = []
        self._market_audits: list[OddsApiMarketAudit] = []
        # Circuit breaker
        self._cb_threshold = max(1, int(settings.PROVIDER_CIRCUIT_BREAKER_THRESHOLD))
        self._cb_cooldown = max(0.0, float(settings.PROVIDER_CIRCUIT_BREAKER_COOLDOWN))
        self._consecutive_failures: int = 0
        self._circuit_open_until: float = 0.0  # monotonic timestamp

    @property
    def circuit_open(self) -> bool:
        if self._consecutive_failures < self._cb_threshold:
            return False
        return time.monotonic() < self._circuit_open_until

    @property
    def consecutive_failures(self) -> int:
        return self._consecutive_failures

    @staticmethod
    def _to_api_bookmaker(bookmaker: str) -> str:
        """Map internal bookmaker keys to odds-api.io bookmaker identifiers."""
        normalized = bookmaker.strip().lower()
        mapping = {
            'stake': 'Stake',
            'betfair': 'Betfair ES',
        }
        return mapping.get(normalized, bookmaker)

    def fetch_events(
        self,
        *,
        sport: str = 'football',
        limit: int = 500,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
    ) -> list[OddsApiEvent]:
        if not self._api_key:
            raise RuntimeError('ODDS_API_IO_KEY is required to ingest odds.')

        params: dict[str, Any] = {
            'apiKey': self._api_key,
            'sport': sport,
            'limit': limit,
            'status': 'pending',
        }
        if date_from:
            from_iso = date_from.astimezone(timezone.utc).isoformat()
            # Keep both keys for compatibility across odds-api versions.
            params['from'] = from_iso
            params['dateFrom'] = from_iso
        if date_to:
            to_iso = date_to.astimezone(timezone.utc).isoformat()
            params['to'] = to_iso
            params['dateTo'] = to_iso

        url = f'{self._base_url}/events'
        payload = self._request_json(url=url, params=params, scope='events')
        if payload is None:
            return []

        raw_events = _extract_list(payload, keys=('data', 'events'))
        events: list[OddsApiEvent] = []

        for raw in raw_events:
            event_id = raw.get('id') or raw.get('eventId') or raw.get('key')
            home = raw.get('home') or raw.get('homeTeam') or raw.get('home_name')
            away = raw.get('away') or raw.get('awayTeam') or raw.get('away_name')
            kickoff_raw = raw.get('date') or raw.get('startTime') or raw.get('commence_time')
            if not event_id or not home or not away or not kickoff_raw:
                continue

            try:
                kickoff = _parse_dt(kickoff_raw)
            except (TypeError, ValueError):
                self._warnings.append('provider=odds-api.io code=payload_error scope=events invalid_kickoff=1')
                continue
            league = raw.get('league')
            if isinstance(league, dict):
                league_name = str(league.get('name') or league.get('key') or '').strip() or None
            else:
                league_name = str(league).strip() if league else None

            events.append(
                OddsApiEvent(
                    event_id=str(event_id),
                    home_team_name=str(home).strip(),
                    away_team_name=str(away).strip(),
                    kickoff_utc=kickoff,
                    league_name=league_name,
                )
            )

        return events

    # --- Generic all-markets fetch -----------------------------------------

    def fetch_all_odds_for_event(
        self,
        event_id: str,
        bookmaker: str = 'stake',
        requested_market_keys: set[str] | None = None,
    ) -> list[OddsLine]:
        """Fetch odds for ALL available markets (totals, h2h, btts) for one event.

        Stops early if the provider is rate-limited (HTTP 429).
        """
        if not self._api_key:
            raise RuntimeError('ODDS_API_IO_KEY is required to ingest odds.')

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

        lines: list[OddsLine] = []

        # Fetch totals (OU 1.5, 2.5, 3.5)
        if fetch_totals:
            lines.extend(self._fetch_totals(event_id, bookmaker))
            if self.rate_limited:
                return lines

        # Fetch head-to-head / 1X2
        if fetch_h2h:
            lines.extend(self._fetch_h2h(event_id, bookmaker))
            if self.rate_limited:
                return lines

        # Fetch BTTS (if available)
        if fetch_btts:
            lines.extend(self._fetch_btts(event_id, bookmaker))

        if fetch_double_chance:
            lines.extend(self._fetch_double_chance(event_id, bookmaker))

        return lines

    def _fetch_totals(self, event_id: str, bookmaker: str) -> list[OddsLine]:
        """Fetch over/under odds for lines 1.5, 2.5, 3.5."""
        payload = self._api_call(event_id, bookmaker, market='totals')
        if payload is None:
            return []

        lines: list[OddsLine] = []
        target_lines = {0.5, 1.5, 2.5, 3.5, 4.5}
        api_bookmaker = self._to_api_bookmaker(bookmaker)

        candidates: dict[float, list[tuple[float, float, datetime]]] = {lv: [] for lv in target_lines}

        for bk_data in _iter_bookmaker_data(payload, api_bookmaker):
            for market in _iter_markets(bk_data, keywords=('total',), exact_keys=('ou_2_5', 'ou25', 'ou_1_5', 'ou_3_5')):
                ts = _get_timestamp(None, market)

                for item in market.get('odds', []):
                    if not isinstance(item, dict):
                        continue
                    line_val = _as_float(item.get('hdp') or item.get('line'))
                    if line_val is None or line_val not in target_lines:
                        continue
                    over = _as_float(item.get('over'))
                    under = _as_float(item.get('under'))
                    if over is not None and under is not None:
                        item_ts = _get_timestamp(item, market)
                        candidates[line_val].append((over, under, item_ts))

                outcomes = market.get('outcomes')
                if isinstance(outcomes, list):
                    over_by_line: dict[float, float] = {}
                    under_by_line: dict[float, float] = {}
                    for outcome in outcomes:
                        name = str(outcome.get('name') or '').lower()
                        price = _as_float(outcome.get('price'))
                        point = _as_float(outcome.get('point'))
                        if price is None or point is None:
                            continue
                        if point not in target_lines:
                            continue
                        if 'over' in name:
                            over_by_line[point] = price
                        elif 'under' in name:
                            under_by_line[point] = price
                    for lv in target_lines:
                        if lv in over_by_line and lv in under_by_line:
                            candidates[lv].append((over_by_line[lv], under_by_line[lv], ts))

        for lv, pairs in candidates.items():
            if not pairs:
                continue
            best = _pick_best_pair(pairs)
            if best is None:
                continue
            over, under, ts = best
            mk = f'OU_{str(lv).replace(".", "_")}'
            lines.append(OddsLine(bookmaker=bookmaker, market_key=mk, selection='OVER', line=lv, odds_decimal=over, captured_at=ts))
            lines.append(OddsLine(bookmaker=bookmaker, market_key=mk, selection='UNDER', line=lv, odds_decimal=under, captured_at=ts))

        self._record_market_audit(
            event_id=event_id,
            bookmaker=bookmaker,
            market='totals',
            status='available_with_lines' if lines else 'available_but_empty',
        )
        return lines

    def _fetch_h2h(self, event_id: str, bookmaker: str) -> list[OddsLine]:
        """Fetch 1X2 / match result odds."""
        payload = self._api_call(event_id, bookmaker, market='h2h')
        if payload is None:
            return []

        lines: list[OddsLine] = []
        seen: set[tuple[str, str, float]] = set()
        api_bookmaker = self._to_api_bookmaker(bookmaker)
        for bk_data in _iter_bookmaker_data(payload, api_bookmaker):
            for market in _iter_markets(
                bk_data,
                keywords=('moneyline', '1x2', 'match winner', 'match_winner', 'match result'),
                exact_keys=('h2h', 'ml'),
            ):
                ts = _get_timestamp(None, market)

                outcomes = market.get('outcomes')
                if isinstance(outcomes, list):
                    for outcome in outcomes:
                        name = str(outcome.get('name') or '').lower()
                        price = _as_float(outcome.get('price'))
                        if price is None:
                            continue

                        if name in ('home', '1', 'home team') or 'home' in name:
                            _append_unique_line(
                                lines,
                                seen,
                                OddsLine(bookmaker=bookmaker, market_key='MATCH_RESULT', selection='HOME', line=0.0, odds_decimal=price, captured_at=ts),
                            )
                        elif name in ('draw', 'x', 'tie'):
                            _append_unique_line(
                                lines,
                                seen,
                                OddsLine(bookmaker=bookmaker, market_key='MATCH_RESULT', selection='DRAW', line=0.0, odds_decimal=price, captured_at=ts),
                            )
                        elif name in ('away', '2', 'away team') or 'away' in name:
                            _append_unique_line(
                                lines,
                                seen,
                                OddsLine(bookmaker=bookmaker, market_key='MATCH_RESULT', selection='AWAY', line=0.0, odds_decimal=price, captured_at=ts),
                            )

                for odds_row in _iter_market_odds(market):
                    home = _as_float(odds_row.get('home'))
                    draw = _as_float(odds_row.get('draw'))
                    away = _as_float(odds_row.get('away'))
                    if home is not None:
                        _append_unique_line(
                            lines,
                            seen,
                            OddsLine(bookmaker=bookmaker, market_key='MATCH_RESULT', selection='HOME', line=0.0, odds_decimal=home, captured_at=ts),
                        )
                    if draw is not None:
                        _append_unique_line(
                            lines,
                            seen,
                            OddsLine(bookmaker=bookmaker, market_key='MATCH_RESULT', selection='DRAW', line=0.0, odds_decimal=draw, captured_at=ts),
                        )
                    if away is not None:
                        _append_unique_line(
                            lines,
                            seen,
                            OddsLine(bookmaker=bookmaker, market_key='MATCH_RESULT', selection='AWAY', line=0.0, odds_decimal=away, captured_at=ts),
                        )

        self._record_market_audit(
            event_id=event_id,
            bookmaker=bookmaker,
            market='h2h',
            status='available_with_lines' if lines else 'available_but_empty',
        )
        return lines

    def _fetch_btts(self, event_id: str, bookmaker: str) -> list[OddsLine]:
        """Fetch BTTS (both teams to score) odds."""
        payload = self._api_call(event_id, bookmaker, market='btts')
        if payload is None:
            return []

        lines: list[OddsLine] = []
        seen: set[tuple[str, str, float]] = set()
        api_bookmaker = self._to_api_bookmaker(bookmaker)
        for bk_data in _iter_bookmaker_data(payload, api_bookmaker):
            for market in _iter_markets(
                bk_data,
                keywords=('both_teams', 'both teams', 'both teams to score'),
                exact_keys=('btts',),
            ):
                ts = _get_timestamp(None, market)

                outcomes = market.get('outcomes')
                if isinstance(outcomes, list):
                    for outcome in outcomes:
                        name = str(outcome.get('name') or '').lower()
                        price = _as_float(outcome.get('price'))
                        if price is None:
                            continue

                        if name in ('yes', 'true', 'si'):
                            _append_unique_line(
                                lines,
                                seen,
                                OddsLine(bookmaker=bookmaker, market_key='BTTS', selection='YES', line=0.0, odds_decimal=price, captured_at=ts),
                            )
                        elif name in ('no', 'false'):
                            _append_unique_line(
                                lines,
                                seen,
                                OddsLine(bookmaker=bookmaker, market_key='BTTS', selection='NO', line=0.0, odds_decimal=price, captured_at=ts),
                            )

                for odds_row in _iter_market_odds(market):
                    yes = _as_float(odds_row.get('yes'))
                    no = _as_float(odds_row.get('no'))
                    if yes is not None:
                        _append_unique_line(
                            lines,
                            seen,
                            OddsLine(bookmaker=bookmaker, market_key='BTTS', selection='YES', line=0.0, odds_decimal=yes, captured_at=ts),
                        )
                    if no is not None:
                        _append_unique_line(
                            lines,
                            seen,
                            OddsLine(bookmaker=bookmaker, market_key='BTTS', selection='NO', line=0.0, odds_decimal=no, captured_at=ts),
                        )

        self._record_market_audit(
            event_id=event_id,
            bookmaker=bookmaker,
            market='btts',
            status='available_with_lines' if lines else 'available_but_empty',
        )
        return lines

    def _fetch_double_chance(self, event_id: str, bookmaker: str) -> list[OddsLine]:
        """Fetch double chance odds (1X / X2 / 12)."""
        payload = self._api_call(event_id, bookmaker, market='double_chance')
        if payload is None:
            return []

        lines: list[OddsLine] = []
        seen: set[tuple[str, str, float]] = set()
        api_bookmaker = self._to_api_bookmaker(bookmaker)
        for bk_data in _iter_bookmaker_data(payload, api_bookmaker):
            for market in _iter_markets(
                bk_data,
                keywords=('double chance', 'double_chance'),
                exact_keys=('dc',),
            ):
                ts = _get_timestamp(None, market)

                for item in _iter_market_odds(market):
                    selection_map = {
                        '1x': 'HOME_DRAW',
                        'x2': 'DRAW_AWAY',
                        '12': 'HOME_AWAY',
                    }
                    for raw_key, selection in selection_map.items():
                        price = _as_float(item.get(raw_key) or item.get(raw_key.upper()))
                        if price is None:
                            continue
                        _append_unique_line(
                            lines,
                            seen,
                            OddsLine(
                                bookmaker=bookmaker,
                                market_key='DOUBLE_CHANCE',
                                selection=selection,
                                line=0.0,
                                odds_decimal=price,
                                captured_at=_get_timestamp(item, market),
                            ),
                        )

                outcomes = market.get('outcomes')
                if isinstance(outcomes, list):
                    for outcome in outcomes:
                        name = str(outcome.get('name') or '').strip().lower()
                        price = _as_float(outcome.get('price'))
                        if price is None:
                            continue

                        selection = None
                        if name in {'1x', 'home or draw', 'draw or home'}:
                            selection = 'HOME_DRAW'
                        elif name in {'x2', 'draw or away', 'away or draw'}:
                            selection = 'DRAW_AWAY'
                        elif name in {'12', 'home or away', 'away or home'}:
                            selection = 'HOME_AWAY'

                        if selection is None:
                            continue

                        _append_unique_line(
                            lines,
                            seen,
                            OddsLine(
                                bookmaker=bookmaker,
                                market_key='DOUBLE_CHANCE',
                                selection=selection,
                                line=0.0,
                                odds_decimal=price,
                                captured_at=ts,
                            ),
                        )

        self._record_market_audit(
            event_id=event_id,
            bookmaker=bookmaker,
            market='double_chance',
            status='available_with_lines' if lines else 'available_but_empty',
        )
        return lines

    # --- Legacy OU 2.5 only ------------------------------------------------

    def fetch_ou25_for_event(self, event_id: str, bookmaker: str = 'stake') -> OddsOu25 | None:
        """Legacy: fetch only OU 2.5 odds."""
        lines = self._fetch_totals(event_id, bookmaker)
        over = next((l for l in lines if l.market_key == 'OU_2_5' and l.selection == 'OVER'), None)
        under = next((l for l in lines if l.market_key == 'OU_2_5' and l.selection == 'UNDER'), None)
        if over and under:
            return OddsOu25(bookmaker=bookmaker, odd_over=over.odds_decimal, odd_under=under.odds_decimal, captured_at=over.captured_at)
        return None

    # --- HTTP helper -------------------------------------------------------

    def _api_call(self, event_id: str, bookmaker: str, market: str) -> dict[str, Any] | None:
        params: dict[str, Any] = {
            'apiKey': self._api_key,
            'eventId': event_id,
            'bookmakers': self._to_api_bookmaker(bookmaker),
            'market': market,
        }
        url = f'{self._base_url}/odds'
        return self._request_json(
            url=url,
            params=params,
            scope=f'odds event={event_id} market={market}',
            audit_event_id=event_id,
            audit_bookmaker=bookmaker,
            audit_market=market,
        )

    def consume_warnings(self) -> list[str]:
        warnings = self._warnings[:]
        self._warnings.clear()
        return warnings

    def consume_market_audits(self) -> list[OddsApiMarketAudit]:
        audits = self._market_audits[:]
        self._market_audits.clear()
        return audits

    def _check_rate_limit_cooldown(self) -> None:
        """Auto-reset rate_limited flag after cooldown period."""
        if self.rate_limited and self._rate_limited_at > 0:
            elapsed = time.monotonic() - self._rate_limited_at
            if elapsed >= _RATE_LIMIT_COOLDOWN_SECONDS:
                self.rate_limited = False
                self._rate_limited_at = 0.0
                self._warnings.append(
                    f'provider=odds-api.io code=rate_limit_reset elapsed_seconds={elapsed:.0f}'
                )

    def _request_json(
        self,
        *,
        url: str,
        params: dict[str, Any],
        scope: str,
        audit_event_id: str | None = None,
        audit_bookmaker: str | None = None,
        audit_market: str | None = None,
    ) -> dict[str, Any] | None:
        self._check_rate_limit_cooldown()
        if self.rate_limited:
            return None

        # Circuit breaker check
        if self.circuit_open:
            self._warnings.append(
                f'provider=odds-api.io code=circuit_open scope={scope} failures={self._consecutive_failures}'
            )
            return None
        # Auto-reset circuit breaker after cooldown
        if self._consecutive_failures >= self._cb_threshold and not self.circuit_open:
            self._warnings.append(
                f'provider=odds-api.io code=circuit_half_open scope={scope} failures={self._consecutive_failures}'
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
                    if isinstance(payload, list):
                        # Some odds-api endpoints return a top-level list.
                        # Normalize to the dict shape expected by parsers.
                        payload = {'data': [item for item in payload if isinstance(item, dict)]}
                    if not isinstance(payload, dict):
                        self._warnings.append(
                            f'provider=odds-api.io code=payload_error scope={scope} attempts={attempt + 1}'
                        )
                        return None
                    # Success: reset circuit breaker
                    self._consecutive_failures = 0
                    return payload
            except httpx.HTTPStatusError as exc:
                status = exc.response.status_code if exc.response is not None else 0
                if status == 429:
                    self.rate_limited = True
                    self._rate_limited_at = time.monotonic()
                    if audit_event_id and audit_bookmaker and audit_market:
                        self._record_market_audit(
                            event_id=audit_event_id,
                            bookmaker=audit_bookmaker,
                            market=audit_market,
                            status='rate_limited',
                        )
                    self._warnings.append(f'provider=odds-api.io code=http_429 scope={scope} attempts={attempt + 1}')
                    return None
                if status == 404 and audit_event_id and audit_bookmaker and audit_market:
                    self._record_market_audit(
                        event_id=audit_event_id,
                        bookmaker=audit_bookmaker,
                        market=audit_market,
                        status='unavailable_market',
                    )
                    return None
                retryable = status >= 500
                if retryable and attempt < self._max_retries:
                    self._warnings.append(
                        f'provider=odds-api.io code=http_{status} scope={scope} retry={attempt + 1}'
                    )
                    self._sleep_backoff(attempt)
                    continue
                self._warnings.append(
                    f'provider=odds-api.io code=http_{status} scope={scope} attempts={attempt + 1}'
                )
                if audit_event_id and audit_bookmaker and audit_market:
                    self._record_market_audit(
                        event_id=audit_event_id,
                        bookmaker=audit_bookmaker,
                        market=audit_market,
                        status='request_failed',
                    )
                # Track failure for circuit breaker
                self._consecutive_failures += 1
                if self._consecutive_failures >= self._cb_threshold:
                    self._circuit_open_until = time.monotonic() + self._cb_cooldown
                return None
            except httpx.RequestError as exc:
                if attempt < self._max_retries:
                    self._warnings.append(
                        f'provider=odds-api.io code=request_error type={exc.__class__.__name__} scope={scope} retry={attempt + 1}'
                    )
                    self._sleep_backoff(attempt)
                    continue
                self._warnings.append(
                    f'provider=odds-api.io code=request_error type={exc.__class__.__name__} scope={scope} attempts={attempt + 1}'
                )
                if audit_event_id and audit_bookmaker and audit_market:
                    self._record_market_audit(
                        event_id=audit_event_id,
                        bookmaker=audit_bookmaker,
                        market=audit_market,
                        status='request_failed',
                    )
                # Track failure for circuit breaker
                self._consecutive_failures += 1
                if self._consecutive_failures >= self._cb_threshold:
                    self._circuit_open_until = time.monotonic() + self._cb_cooldown
                return None
            except ValueError:
                if audit_event_id and audit_bookmaker and audit_market:
                    self._record_market_audit(
                        event_id=audit_event_id,
                        bookmaker=audit_bookmaker,
                        market=audit_market,
                        status='payload_error',
                    )
                self._warnings.append(
                    f'provider=odds-api.io code=payload_error scope={scope} attempts={attempt + 1}'
                )
                return None

        return None

    def _record_market_audit(
        self,
        *,
        event_id: str,
        bookmaker: str,
        market: str,
        status: str,
    ) -> None:
        self._market_audits.append(
            OddsApiMarketAudit(
                event_id=str(event_id),
                bookmaker=str(bookmaker),
                market=str(market),
                status=str(status),
            )
        )

    def _sleep_backoff(self, attempt: int) -> None:
        if self._retry_backoff <= 0:
            return
        base = self._retry_backoff * (2 ** attempt)
        jitter = base * (0.5 + random.random() * 0.5)  # [50%-100%] of base
        time.sleep(jitter)


# ---------------------------------------------------------------------------
# Parsing helpers
# ---------------------------------------------------------------------------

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


def _parse_dt(value: Any) -> datetime:
    if isinstance(value, datetime):
        return value.astimezone(timezone.utc) if value.tzinfo else value.replace(tzinfo=timezone.utc)
    parsed = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
    return parsed.astimezone(timezone.utc) if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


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


def _iter_bookmaker_data(payload: dict[str, Any], bookmaker: str):
    """Yield bookmaker data dicts from the API response.

    Uses exact case-insensitive match to avoid mixing data from similarly-named
    bookmakers (e.g. "Betfair ES" vs "Betfair Exchange").
    """
    bookmakers = payload.get('bookmakers')
    if not isinstance(bookmakers, dict):
        return
    target = bookmaker.strip().lower()
    for key, data in bookmakers.items():
        if str(key).strip().lower() != target:
            continue
        # Newer API responses provide a list of market objects directly
        # under the bookmaker key. Normalize to {'markets': [...]}.
        if isinstance(data, list):
            yield {'markets': data}
            continue
        if isinstance(data, dict):
            if isinstance(data.get('markets'), list):
                yield data
                continue
            # Older/alternate shape: map of market_name -> market_payload.
            market_values = [value for value in data.values() if isinstance(value, dict)]
            if market_values:
                yield {'markets': market_values}


def _iter_markets(bk_data: dict[str, Any], keywords: tuple[str, ...] = (), exact_keys: tuple[str, ...] = ()):
    """Yield market dicts matching any keyword or exact key."""
    markets = bk_data.get('markets')
    if not isinstance(markets, list):
        return
    for market in markets:
        if not isinstance(market, dict):
            continue
        name = str(market.get('name') or market.get('key') or '').lower()
        if any(kw in name for kw in keywords) or name in exact_keys:
            yield market


def _iter_market_odds(market: dict[str, Any]):
    odds = market.get('odds')
    if not isinstance(odds, list):
        return
    for item in odds:
        if isinstance(item, dict):
            yield item


def _append_unique_line(
    lines: list[OddsLine],
    seen: set[tuple[str, str, float]],
    line: OddsLine,
) -> None:
    key = (line.market_key, line.selection, line.line)
    if key in seen:
        return
    seen.add(key)
    lines.append(line)


def _pick_best_pair(
    pairs: list[tuple[float, float, datetime]],
) -> tuple[float, float, datetime] | None:
    """From multiple (over, under, ts) candidates, pick the most realistic pair.

    A proper sportsbook pair sums to roughly 2.0 (with ~5% vig).  Exchange
    back/lay prices or aggregated extremes produce sums far from 2.0.
    We pick the pair whose over+under sum is closest to 2.0.
    """
    if not pairs:
        return None
    return min(pairs, key=lambda p: abs(p[0] + p[1] - 2.0))


def _get_timestamp(item: dict[str, Any] | None, market: dict[str, Any]) -> datetime:
    updated = None
    if item:
        updated = item.get('updatedAt')
    if not updated:
        updated = market.get('updatedAt')
    if not updated:
        return datetime.now(timezone.utc)
    try:
        return _parse_dt(updated)
    except (TypeError, ValueError):
        return datetime.now(timezone.utc)
