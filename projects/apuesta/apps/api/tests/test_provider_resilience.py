from __future__ import annotations

from datetime import date

import httpx

from app.core.settings import Settings
from app.providers.football_data_provider import FootballDataProvider
from app.providers.odds_api_io_provider import OddsApiIOProvider
from app.providers.the_odds_api_provider import TheOddsApiProvider
from app.providers.sportmonks_provider import SportmonksProvider


def _response(status_code: int, payload: dict) -> httpx.Response:
    request = httpx.Request('GET', 'https://example.test')
    return httpx.Response(status_code=status_code, request=request, json=payload)


def test_football_provider_retries_on_request_error(monkeypatch):
    settings = Settings(
        FOOTBALL_DATA_TOKEN='test-token',
        PROVIDER_HTTP_MAX_RETRIES=1,
        PROVIDER_HTTP_RETRY_BACKOFF_SECONDS=0.0,
    )
    provider = FootballDataProvider(settings)
    calls = {'count': 0}

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def get(self, *args, **kwargs):
            calls['count'] += 1
            if calls['count'] == 1:
                raise httpx.ReadTimeout('timeout', request=httpx.Request('GET', 'https://example.test'))
            return _response(200, {'competition': {'name': 'LaLiga'}, 'matches': []})

    monkeypatch.setattr('app.providers.football_data_provider.httpx.Client', FakeClient)

    matches = provider.fetch_matches('PD', 2026)
    warnings = provider.consume_warnings()

    assert matches == []
    assert calls['count'] == 2
    assert any('provider=football-data.org' in warning and 'retry=1' in warning for warning in warnings)


def test_football_provider_maps_epl_to_pl_upstream(monkeypatch):
    settings = Settings(
        FOOTBALL_DATA_TOKEN='test-token',
        PROVIDER_HTTP_MAX_RETRIES=0,
        PROVIDER_HTTP_RETRY_BACKOFF_SECONDS=0.0,
    )
    provider = FootballDataProvider(settings)
    requested_urls: list[str] = []

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def get(self, url, *args, **kwargs):
            requested_urls.append(str(url))
            return _response(200, {'competition': {'name': 'Premier League'}, 'matches': []})

    monkeypatch.setattr('app.providers.football_data_provider.httpx.Client', FakeClient)

    matches = provider.fetch_matches('EPL', 2026)

    assert matches == []
    assert requested_urls == ['https://api.football-data.org/v4/competitions/PL/matches']


def test_the_odds_api_provider_disables_after_auth_failure(monkeypatch):
    settings = Settings(
        THE_ODDS_API_KEY='test-key',
        PROVIDER_HTTP_MAX_RETRIES=1,
        PROVIDER_HTTP_RETRY_BACKOFF_SECONDS=0.0,
    )
    provider = TheOddsApiProvider(settings)
    calls = {'count': 0}

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def get(self, *args, **kwargs):
            calls['count'] += 1
            return _response(401, {'error': 'unauthorized'})

    monkeypatch.setattr('app.providers.the_odds_api_provider.httpx.Client', FakeClient)

    events_first = provider.fetch_events(competitions={'EPL'})
    warnings_first = provider.consume_warnings()
    events_second = provider.fetch_events(competitions={'EPL'})
    warnings_second = provider.consume_warnings()

    assert events_first == []
    assert events_second == []
    assert calls['count'] == 1
    assert warnings_first == ['provider=the-odds-api.com code=http_401 scope=auth disabled=1']
    assert warnings_second == []


def test_odds_provider_retries_on_http_5xx_then_succeeds(monkeypatch):
    settings = Settings(
        ODDS_API_IO_KEY='test-key',
        PROVIDER_HTTP_MAX_RETRIES=1,
        PROVIDER_HTTP_RETRY_BACKOFF_SECONDS=0.0,
    )
    provider = OddsApiIOProvider(settings)
    calls = {'count': 0}

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def get(self, *args, **kwargs):
            calls['count'] += 1
            if calls['count'] == 1:
                return _response(503, {'error': 'temporary'})
            return _response(
                200,
                {
                    'data': [
                        {
                            'id': 'evt-1',
                            'home': 'Real Madrid',
                            'away': 'Barcelona',
                            'date': '2026-03-10T20:00:00Z',
                            'league': 'La Liga',
                        }
                    ]
                },
            )

    monkeypatch.setattr('app.providers.odds_api_io_provider.httpx.Client', FakeClient)

    events = provider.fetch_events()
    warnings = provider.consume_warnings()

    assert len(events) == 1
    assert calls['count'] == 2
    assert any('provider=odds-api.io' in warning and 'code=http_503' in warning for warning in warnings)


def test_odds_provider_marks_rate_limited_on_429(monkeypatch):
    settings = Settings(
        ODDS_API_IO_KEY='test-key',
        PROVIDER_HTTP_MAX_RETRIES=2,
        PROVIDER_HTTP_RETRY_BACKOFF_SECONDS=0.0,
    )
    provider = OddsApiIOProvider(settings)

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def get(self, *args, **kwargs):
            return _response(429, {'error': 'rate limited'})

    monkeypatch.setattr('app.providers.odds_api_io_provider.httpx.Client', FakeClient)

    events = provider.fetch_events()
    warnings = provider.consume_warnings()

    assert events == []
    assert provider.rate_limited is True
    assert any('provider=odds-api.io' in warning and 'code=http_429' in warning for warning in warnings)


def test_odds_provider_accepts_top_level_list_payload(monkeypatch):
    settings = Settings(
        ODDS_API_IO_KEY='test-key',
        PROVIDER_HTTP_MAX_RETRIES=0,
        PROVIDER_HTTP_RETRY_BACKOFF_SECONDS=0.0,
    )
    provider = OddsApiIOProvider(settings)

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def get(self, *args, **kwargs):
            request = httpx.Request('GET', 'https://example.test')
            return httpx.Response(
                200,
                request=request,
                json=[
                    {
                        'id': 'evt-1',
                        'home': 'Real Madrid',
                        'away': 'Barcelona',
                        'date': '2026-03-10T20:00:00Z',
                        'league': {'name': 'La Liga'},
                    }
                ],
            )

    monkeypatch.setattr('app.providers.odds_api_io_provider.httpx.Client', FakeClient)

    events = provider.fetch_events()
    assert len(events) == 1
    assert events[0].event_id == 'evt-1'


def test_odds_provider_skips_non_numeric_prices_without_crashing(monkeypatch):
    settings = Settings(
        ODDS_API_IO_KEY='test-key',
        PROVIDER_HTTP_MAX_RETRIES=0,
        PROVIDER_HTTP_RETRY_BACKOFF_SECONDS=0.0,
    )
    provider = OddsApiIOProvider(settings)

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def get(self, _url, params=None):
            request = httpx.Request('GET', 'https://example.test')
            market = (params or {}).get('market')
            if market == 'totals':
                payload = {
                    'bookmakers': {
                        'Stake': [
                            {
                                'name': 'totals',
                                'odds': [
                                    {'hdp': 2.5, 'over': '1.95', 'under': 'N/A'},
                                ],
                            }
                        ]
                    }
                }
            else:
                payload = {'bookmakers': {'Stake': []}}
            return httpx.Response(200, request=request, json=payload)

    monkeypatch.setattr('app.providers.odds_api_io_provider.httpx.Client', FakeClient)

    lines = provider.fetch_all_odds_for_event('evt-1', bookmaker='stake')
    assert lines == []


def test_odds_provider_fetches_only_requested_market_groups(monkeypatch):
    settings = Settings(
        ODDS_API_IO_KEY='test-key',
        PROVIDER_HTTP_MAX_RETRIES=0,
        PROVIDER_HTTP_RETRY_BACKOFF_SECONDS=0.0,
    )
    provider = OddsApiIOProvider(settings)
    called_markets: list[str] = []

    def fake_api_call(_event_id: str, _bookmaker: str, market: str):
        called_markets.append(market)
        return {'bookmakers': {'Stake': []}}

    monkeypatch.setattr(provider, '_api_call', fake_api_call)

    provider.fetch_all_odds_for_event(
        'evt-1',
        bookmaker='stake',
        requested_market_keys={'MATCH_RESULT'},
    )
    assert called_markets == ['h2h']

    called_markets.clear()
    provider.fetch_all_odds_for_event(
        'evt-1',
        bookmaker='stake',
        requested_market_keys={'OU_2_5', 'BTTS'},
    )
    assert called_markets == ['totals', 'btts']

    called_markets.clear()
    provider.fetch_all_odds_for_event(
        'evt-1',
        bookmaker='stake',
        requested_market_keys={'DOUBLE_CHANCE'},
    )
    assert called_markets == ['double_chance']


def test_odds_provider_classifies_market_404_and_empty_payload_as_non_fatal(monkeypatch):
    settings = Settings(
        ODDS_API_IO_KEY='test-key',
        PROVIDER_HTTP_MAX_RETRIES=0,
        PROVIDER_HTTP_RETRY_BACKOFF_SECONDS=0.0,
    )
    provider = OddsApiIOProvider(settings)

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def get(self, _url, params=None):
            request = httpx.Request('GET', 'https://example.test')
            market = (params or {}).get('market')
            if market == 'h2h':
                return httpx.Response(404, request=request, json={'message': 'not found'})
            return httpx.Response(200, request=request, json={'bookmakers': {'Stake': []}})

    monkeypatch.setattr('app.providers.odds_api_io_provider.httpx.Client', FakeClient)

    lines = provider.fetch_all_odds_for_event('evt-404', bookmaker='stake')
    audits = provider.consume_market_audits()
    warnings = provider.consume_warnings()

    assert lines == []
    assert warnings == []
    assert {(audit.market, audit.status) for audit in audits} == {
        ('totals', 'available_but_empty'),
        ('h2h', 'unavailable_market'),
        ('btts', 'available_but_empty'),
        ('double_chance', 'available_but_empty'),
    }


def test_odds_provider_parses_stake_ml_shape_from_odds_rows(monkeypatch):
    settings = Settings(
        ODDS_API_IO_KEY='test-key',
        PROVIDER_HTTP_MAX_RETRIES=0,
        PROVIDER_HTTP_RETRY_BACKOFF_SECONDS=0.0,
    )
    provider = OddsApiIOProvider(settings)

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def get(self, _url, params=None):
            request = httpx.Request('GET', 'https://example.test')
            market = (params or {}).get('market')
            if market == 'h2h':
                payload = {
                    'bookmakers': {
                        'Stake': [
                            {
                                'name': 'ML',
                                'updatedAt': '2026-03-21T12:00:00Z',
                                'odds': [
                                    {
                                        'home': '1.90',
                                        'draw': '3.50',
                                        'away': '3.75',
                                    }
                                ],
                            }
                        ]
                    }
                }
            else:
                payload = {'bookmakers': {'Stake': []}}
            return httpx.Response(200, request=request, json=payload)

    monkeypatch.setattr('app.providers.odds_api_io_provider.httpx.Client', FakeClient)

    lines = provider.fetch_all_odds_for_event(
        'evt-ml',
        bookmaker='stake',
        requested_market_keys={'MATCH_RESULT'},
    )

    assert {(line.market_key, line.selection, line.odds_decimal) for line in lines} == {
        ('MATCH_RESULT', 'HOME', 1.9),
        ('MATCH_RESULT', 'DRAW', 3.5),
        ('MATCH_RESULT', 'AWAY', 3.75),
    }


def test_odds_provider_parses_double_chance_rows(monkeypatch):
    settings = Settings(
        ODDS_API_IO_KEY='test-key',
        PROVIDER_HTTP_MAX_RETRIES=0,
        PROVIDER_HTTP_RETRY_BACKOFF_SECONDS=0.0,
    )
    provider = OddsApiIOProvider(settings)

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def get(self, _url, params=None):
            request = httpx.Request('GET', 'https://example.test')
            market = (params or {}).get('market')
            if market == 'double_chance':
                payload = {
                    'bookmakers': {
                        'Stake': [
                            {
                                'name': 'Double Chance',
                                'updatedAt': '2026-03-21T12:00:00Z',
                                'odds': [
                                    {
                                        '1X': '1.23',
                                        '12': '1.27',
                                        'X2': '2.07',
                                    }
                                ],
                            }
                        ]
                    }
                }
            else:
                payload = {'bookmakers': {'Stake': []}}
            return httpx.Response(200, request=request, json=payload)

    monkeypatch.setattr('app.providers.odds_api_io_provider.httpx.Client', FakeClient)

    lines = provider.fetch_all_odds_for_event(
        'evt-dc',
        bookmaker='stake',
        requested_market_keys={'DOUBLE_CHANCE'},
    )

    assert {(line.market_key, line.selection, line.odds_decimal) for line in lines} == {
        ('DOUBLE_CHANCE', 'HOME_DRAW', 1.23),
        ('DOUBLE_CHANCE', 'HOME_AWAY', 1.27),
        ('DOUBLE_CHANCE', 'DRAW_AWAY', 2.07),
    }


def test_odds_provider_parses_stake_btts_shape_from_odds_rows(monkeypatch):
    settings = Settings(
        ODDS_API_IO_KEY='test-key',
        PROVIDER_HTTP_MAX_RETRIES=0,
        PROVIDER_HTTP_RETRY_BACKOFF_SECONDS=0.0,
    )
    provider = OddsApiIOProvider(settings)

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def get(self, _url, params=None):
            request = httpx.Request('GET', 'https://example.test')
            market = (params or {}).get('market')
            if market == 'btts':
                payload = {
                    'bookmakers': {
                        'Stake': [
                            {
                                'name': 'Both Teams To Score',
                                'updatedAt': '2026-03-21T12:00:00Z',
                                'odds': [
                                    {
                                        'yes': '1.66',
                                        'no': '2.15',
                                    }
                                ],
                            }
                        ]
                    }
                }
            else:
                payload = {'bookmakers': {'Stake': []}}
            return httpx.Response(200, request=request, json=payload)

    monkeypatch.setattr('app.providers.odds_api_io_provider.httpx.Client', FakeClient)

    lines = provider.fetch_all_odds_for_event(
        'evt-btts',
        bookmaker='stake',
        requested_market_keys={'BTTS'},
    )

    assert {(line.market_key, line.selection, line.odds_decimal) for line in lines} == {
        ('BTTS', 'YES', 1.66),
        ('BTTS', 'NO', 2.15),
    }


def test_sportmonks_provider_fetch_match_xg_respects_explicit_date_window(monkeypatch):
    settings = Settings(
        SPORTMONKS_API_TOKEN='test-token',
        SPORTMONKS_ENABLED=True,
        SPORTMONKS_XG_ENABLED=True,
        SPORTMONKS_XG_COMPETITIONS='PD',
        SPORTMONKS_LEAGUE_ID_PD=564,
        PROVIDER_HTTP_MAX_RETRIES=0,
        PROVIDER_HTTP_RETRY_BACKOFF_SECONDS=0.0,
    )
    provider = SportmonksProvider(settings)
    captured_urls: list[str] = []
    captured_params: list[dict[str, object] | None] = []

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def get(self, url, params=None):
            captured_urls.append(str(url))
            captured_params.append(dict(params or {}))
            request = httpx.Request('GET', str(url))
            return httpx.Response(
                200,
                request=request,
                json={
                    'data': [
                        {
                            'id': 123,
                            'starting_at': '2026-03-01T20:00:00Z',
                            'league_id': 564,
                            'participants': [
                                {'id': 1, 'name': 'Home FC', 'location': 'home'},
                                {'id': 2, 'name': 'Away FC', 'location': 'away'},
                            ],
                            'xgFixture': {'home_xg': 1.2, 'away_xg': 0.8},
                        }
                    ],
                    'pagination': {'next_page': None},
                },
            )

    monkeypatch.setattr('app.providers.sportmonks_provider.httpx.Client', FakeClient)

    rows = provider.fetch_match_xg(
        competition_code='PD',
        season=2025,
        include_without_xg=False,
        date_from=date(2026, 3, 1),
        date_to=date(2026, 3, 2),
    )
    assert len(rows) == 1
    assert rows[0].home_xg == 1.2
    assert rows[0].away_xg == 0.8
    assert any('/fixtures/between/2026-03-01/2026-03-02' in url for url in captured_urls)
    assert captured_params[0] is not None
    assert captured_params[0]['filters'] == 'fixtureLeagues:564'
    assert 'leagues' not in captured_params[0]


def test_sportmonks_provider_maps_legacy_leagues_filter_key_to_v3_filters(monkeypatch):
    settings = Settings(
        SPORTMONKS_API_TOKEN='test-token',
        SPORTMONKS_ENABLED=True,
        SPORTMONKS_XG_ENABLED=True,
        SPORTMONKS_XG_COMPETITIONS='EPL',
        SPORTMONKS_LEAGUE_FILTER_KEY='leagues',
        SPORTMONKS_LEAGUE_ID_EPL=8,
        PROVIDER_HTTP_MAX_RETRIES=0,
        PROVIDER_HTTP_RETRY_BACKOFF_SECONDS=0.0,
    )
    provider = SportmonksProvider(settings)
    captured_params: list[dict[str, object] | None] = []

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def get(self, url, params=None):
            captured_params.append(dict(params or {}))
            request = httpx.Request('GET', str(url))
            return httpx.Response(200, request=request, json={'data': [], 'pagination': {'next_page': None}})

    monkeypatch.setattr('app.providers.sportmonks_provider.httpx.Client', FakeClient)

    rows = provider.fetch_match_xg(
        competition_code='EPL',
        season=2025,
        include_without_xg=False,
        date_from=date(2025, 8, 1),
        date_to=date(2025, 8, 1),
    )

    assert rows == []
    assert captured_params[0] is not None
    assert captured_params[0]['filters'] == 'fixtureLeagues:8'
    assert 'leagues' not in captured_params[0]


def test_sportmonks_provider_extracts_additional_statistics_metric_rows(monkeypatch):
    settings = Settings(
        SPORTMONKS_API_TOKEN='test-token',
        SPORTMONKS_ENABLED=True,
        SPORTMONKS_XG_ENABLED=True,
        SPORTMONKS_XG_COMPETITIONS='PD',
        SPORTMONKS_LEAGUE_ID_PD=564,
        PROVIDER_HTTP_MAX_RETRIES=0,
        PROVIDER_HTTP_RETRY_BACKOFF_SECONDS=0.0,
    )
    provider = SportmonksProvider(settings)

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def get(self, url, params=None):
            request = httpx.Request('GET', str(url))
            return httpx.Response(
                200,
                request=request,
                json={
                    'data': [
                        {
                            'id': 456,
                            'starting_at': '2026-03-03T20:00:00Z',
                            'league_id': 564,
                            'participants': [
                                {'id': 10, 'name': 'Home FC', 'location': 'home'},
                                {'id': 20, 'name': 'Away FC', 'location': 'away'},
                            ],
                            'xgFixture': {'home_xg': 1.1, 'away_xg': 0.9},
                            'statistics': [
                                {
                                    'participant_id': 10,
                                    'value': 5,
                                    'period': 'FT',
                                    'type': {'developer_name': 'Shots On Target'},
                                },
                                {
                                    'participant_id': 20,
                                    'value': 3,
                                    'period': 'FT',
                                    'type': {'developer_name': 'Shots On Target'},
                                },
                            ],
                        }
                    ],
                    'pagination': {'next_page': None},
                },
            )

    monkeypatch.setattr('app.providers.sportmonks_provider.httpx.Client', FakeClient)

    rows = provider.fetch_match_xg(
        competition_code='PD',
        season=2025,
        include_without_xg=False,
        date_from=date(2026, 3, 3),
        date_to=date(2026, 3, 3),
    )
    assert len(rows) == 1
    metric_rows = rows[0].metric_rows or []
    metric_keys = {(row.get('metric_key'), row.get('side')) for row in metric_rows}
    assert ('shots_on_target', 'HOME') in metric_keys
    assert ('shots_on_target', 'AWAY') in metric_keys
