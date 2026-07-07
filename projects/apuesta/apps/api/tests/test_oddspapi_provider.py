from __future__ import annotations

from datetime import datetime, timezone

import httpx

from app.core.settings import Settings
from app.providers.oddspapi_provider import OddsPapiProvider


def _response(status_code: int, payload) -> httpx.Response:  # noqa: ANN001
    request = httpx.Request('GET', 'https://example.test')
    return httpx.Response(status_code=status_code, request=request, json=payload)


def test_oddspapi_provider_fetch_events_parses_ids_and_names(monkeypatch):
    settings = Settings(
        ODDSPAPI_ENABLED=True,
        ODDSPAPI_KEY='test-key',
        PROVIDER_HTTP_MAX_RETRIES=0,
        PROVIDER_HTTP_RETRY_BACKOFF_SECONDS=0.0,
    )
    provider = OddsPapiProvider(settings)

    requested_urls: list[str] = []
    requested_params: list[dict[str, object] | None] = []

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def get(self, url, params=None, headers=None):  # noqa: ANN001, ANN002
            text = str(url)
            requested_urls.append(text)
            requested_params.append(params)
            if '/v4/tournaments' in text:
                return _response(
                    200,
                    [
                        {
                            'tournamentId': 8,
                            'tournamentSlug': 'laliga',
                            'tournamentName': 'LaLiga',
                            'categorySlug': 'spain',
                            'categoryName': 'Spain',
                        }
                    ],
                )
            if '/v4/fixtures' in text:
                return _response(
                    200,
                    [
                        {
                            'fixtureId': 'id-fixture-1',
                            'participant1Name': 'Real Madrid',
                            'participant2Name': 'Barcelona',
                            'startTime': '2026-03-10T20:00:00Z',
                            'tournamentName': 'LaLiga',
                        }
                    ],
                )
            return _response(200, [])

    monkeypatch.setattr('app.providers.oddspapi_provider.httpx.Client', FakeClient)

    events = provider.fetch_events(
        limit=50,
        competitions={'PD'},
        date_from=datetime(2026, 3, 10, 0, 0, tzinfo=timezone.utc),
        date_to=datetime(2026, 3, 11, 0, 0, tzinfo=timezone.utc),
    )
    assert len(events) == 1
    assert events[0].event_id == 'oddspapi:id-fixture-1'
    assert events[0].home_team_name == 'Real Madrid'
    assert events[0].away_team_name == 'Barcelona'
    assert requested_urls == [
        'https://api.oddspapi.io/v4/tournaments',
        'https://api.oddspapi.io/v4/fixtures',
    ]
    assert requested_params
    assert (requested_params[0] or {}).get('sportId') == 10
    assert (requested_params[1] or {}).get('tournamentId') == 8


def test_oddspapi_provider_fetch_events_supports_epl_target(monkeypatch):
    settings = Settings(
        ODDSPAPI_ENABLED=True,
        ODDSPAPI_KEY='test-key',
        ODDSPAPI_SPORT_KEY_EPL='england::premier-league',
        PROVIDER_HTTP_MAX_RETRIES=0,
        PROVIDER_HTTP_RETRY_BACKOFF_SECONDS=0.0,
    )
    provider = OddsPapiProvider(settings)

    requested_params: list[dict[str, object] | None] = []

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def get(self, url, params=None, headers=None):  # noqa: ANN001, ANN002
            text = str(url)
            requested_params.append(params)
            if '/v4/tournaments' in text:
                return _response(
                    200,
                    [
                        {
                            'tournamentId': 17,
                            'tournamentSlug': 'premier-league',
                            'tournamentName': 'Premier League',
                            'categorySlug': 'england',
                            'categoryName': 'England',
                        }
                    ],
                )
            if '/v4/fixtures' in text:
                return _response(
                    200,
                    [
                        {
                            'fixtureId': 'fixture-epl-1',
                            'participant1Name': 'Arsenal',
                            'participant2Name': 'Liverpool',
                            'startTime': '2026-03-10T20:00:00Z',
                            'tournamentName': 'Premier League',
                        }
                    ],
                )
            return _response(200, [])

    monkeypatch.setattr('app.providers.oddspapi_provider.httpx.Client', FakeClient)

    events = provider.fetch_events(
        limit=20,
        competitions={'EPL'},
        date_from=datetime(2026, 3, 10, 0, 0, tzinfo=timezone.utc),
        date_to=datetime(2026, 3, 11, 0, 0, tzinfo=timezone.utc),
    )

    assert len(events) == 1
    assert events[0].home_team_name == 'Arsenal'
    assert events[0].away_team_name == 'Liverpool'
    assert (requested_params[0] or {}).get('sportId') == 10
    assert (requested_params[1] or {}).get('tournamentId') == 17


def test_oddspapi_provider_fetch_events_supports_world_cup_target(monkeypatch):
    settings = Settings(
        ODDSPAPI_ENABLED=True,
        ODDSPAPI_KEY='test-key',
        PROVIDER_HTTP_MAX_RETRIES=0,
        PROVIDER_HTTP_RETRY_BACKOFF_SECONDS=0.0,
    )
    provider = OddsPapiProvider(settings)

    requested_params: list[dict[str, object] | None] = []

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def get(self, url, params=None, headers=None):  # noqa: ANN001, ANN002
            requested_params.append(params)
            if '/v4/tournaments' in str(url):
                return _response(
                    200,
                    [
                        {
                            'tournamentId': 99,
                            'tournamentSlug': 'fifa-world-cup',
                            'tournamentName': 'FIFA World Cup',
                            'categorySlug': 'international',
                            'categoryName': 'International',
                        }
                    ],
                )
            if '/v4/fixtures' in str(url):
                return _response(200, [])
            return _response(200, [])

    monkeypatch.setattr('app.providers.oddspapi_provider.httpx.Client', FakeClient)

    events = provider.fetch_events(competitions={'WC'})

    assert events == []
    assert (requested_params[0] or {}).get('sportId') == 10
    assert (requested_params[1] or {}).get('tournamentId') == 99


def test_oddspapi_provider_fetch_all_odds_for_event_parses_markets(monkeypatch):
    settings = Settings(
        ODDSPAPI_ENABLED=True,
        ODDSPAPI_KEY='test-key',
        PROVIDER_HTTP_MAX_RETRIES=0,
        PROVIDER_HTTP_RETRY_BACKOFF_SECONDS=0.0,
    )
    provider = OddsPapiProvider(settings)

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def get(self, url, params=None, headers=None):  # noqa: ANN001, ANN002
            text = str(url)
            if '/v4/tournaments' in text:
                return _response(
                    200,
                    [
                        {
                            'tournamentId': 8,
                            'tournamentSlug': 'laliga',
                            'tournamentName': 'LaLiga',
                            'categorySlug': 'spain',
                            'categoryName': 'Spain',
                        }
                    ],
                )
            if '/v4/fixtures' in text:
                return _response(
                    200,
                    [
                        {
                            'fixtureId': 'id-fixture-1',
                            'participant1Name': 'Real Madrid',
                            'participant2Name': 'Barcelona',
                            'startTime': '2026-03-10T20:00:00Z',
                            'tournamentName': 'LaLiga',
                        }
                    ],
                )
            if '/v4/odds' in text:
                return _response(
                    200,
                    {
                        'bookmakerOdds': {
                            'betfair.es': {
                                'markets': {
                                    '101': {
                                        'outcomes': {
                                            '101': {'players': {'0': {'price': 1.8, 'changedAt': '2026-03-10T19:40:00Z', 'active': True}}},
                                            '102': {'players': {'0': {'price': 3.5, 'changedAt': '2026-03-10T19:40:00Z', 'active': True}}},
                                            '103': {'players': {'0': {'price': 4.1, 'changedAt': '2026-03-10T19:40:00Z', 'active': True}}},
                                        }
                                    },
                                    '1010': {
                                        'outcomes': {
                                            '1010': {'players': {'0': {'price': 1.95, 'changedAt': '2026-03-10T19:40:00Z', 'active': True}}},
                                            '1011': {'players': {'0': {'price': 1.85, 'changedAt': '2026-03-10T19:40:00Z', 'active': True}}},
                                        }
                                    },
                                    '104': {
                                        'outcomes': {
                                            '104': {'players': {'0': {'price': 1.72, 'changedAt': '2026-03-10T19:40:00Z', 'active': True}}},
                                            '105': {'players': {'0': {'price': 2.08, 'changedAt': '2026-03-10T19:40:00Z', 'active': True}}},
                                        }
                                    },
                                    '101902': {
                                        'outcomes': {
                                            '101902': {'players': {'0': {'price': 1.22, 'changedAt': '2026-03-10T19:40:00Z', 'active': True}}},
                                            '101903': {'players': {'0': {'price': 1.28, 'changedAt': '2026-03-10T19:40:00Z', 'active': True}}},
                                            '101904': {'players': {'0': {'price': 2.05, 'changedAt': '2026-03-10T19:40:00Z', 'active': True}}},
                                        }
                                    },
                                    '10803': {
                                        'outcomes': {
                                            '10803': {'players': {'0': {'price': 1.91, 'changedAt': '2026-03-10T19:40:00Z', 'active': True}}},
                                            '10804': {'players': {'0': {'price': 1.87, 'changedAt': '2026-03-10T19:40:00Z', 'active': True}}},
                                        }
                                    },
                                    '10930': {
                                        'outcomes': {
                                            '10930': {'players': {'0': {'price': 1.83, 'changedAt': '2026-03-10T19:40:00Z', 'active': True}}},
                                            '10931': {'players': {'0': {'price': 1.99, 'changedAt': '2026-03-10T19:40:00Z', 'active': True}}},
                                        }
                                    },
                                }
                            }
                        }
                    },
                )
            return _response(200, [])

    monkeypatch.setattr('app.providers.oddspapi_provider.httpx.Client', FakeClient)
    events = provider.fetch_events(limit=20, competitions={'PD'})
    assert len(events) == 1

    lines = provider.fetch_all_odds_for_event(
        events[0].event_id,
        bookmaker='betfair',
        requested_market_keys={'MATCH_RESULT', 'OU_2_5', 'BTTS', 'DOUBLE_CHANCE', 'CORNERS_OU_9_5', 'CARDS_OU_4_5'},
    )
    market_selection = {(line.market_key, line.selection) for line in lines}
    assert ('MATCH_RESULT', 'HOME') in market_selection
    assert ('MATCH_RESULT', 'DRAW') in market_selection
    assert ('MATCH_RESULT', 'AWAY') in market_selection
    assert ('OU_2_5', 'OVER') in market_selection
    assert ('OU_2_5', 'UNDER') in market_selection
    assert ('BTTS', 'YES') in market_selection
    assert ('BTTS', 'NO') in market_selection
    assert ('DOUBLE_CHANCE', 'HOME_DRAW') in market_selection
    assert ('DOUBLE_CHANCE', 'DRAW_AWAY') in market_selection
    assert ('DOUBLE_CHANCE', 'HOME_AWAY') in market_selection
    assert ('CORNERS_OU_9_5', 'OVER') in market_selection
    assert ('CORNERS_OU_9_5', 'UNDER') in market_selection
    assert ('CARDS_OU_4_5', 'OVER') in market_selection
    assert ('CARDS_OU_4_5', 'UNDER') in market_selection
    assert ('OU_0_5', 'OVER') not in market_selection


def test_oddspapi_provider_marks_rate_limited_on_429(monkeypatch):
    settings = Settings(
        ODDSPAPI_ENABLED=True,
        ODDSPAPI_KEY='test-key',
        PROVIDER_HTTP_MAX_RETRIES=1,
        PROVIDER_HTTP_RETRY_BACKOFF_SECONDS=0.0,
    )
    provider = OddsPapiProvider(settings)

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def get(self, *args, **kwargs):  # noqa: ANN002, ANN003
            return _response(429, {'error': 'rate limited'})

    monkeypatch.setattr('app.providers.oddspapi_provider.httpx.Client', FakeClient)

    events = provider.fetch_events(limit=20, competitions={'PD'})
    warnings = provider.consume_warnings()

    assert events == []
    assert provider.rate_limited is True
    assert any('provider=oddspapi.com' in warning and 'code=http_429' in warning for warning in warnings)
