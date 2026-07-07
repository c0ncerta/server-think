from __future__ import annotations

from datetime import datetime, timezone

import httpx

from app.core.settings import Settings
from app.providers.the_odds_api_provider import TheOddsApiProvider


def _response(status_code: int, payload) -> httpx.Response:  # noqa: ANN001
    request = httpx.Request('GET', 'https://example.test')
    return httpx.Response(status_code=status_code, request=request, json=payload)


def test_the_odds_api_provider_fetch_events_parses_ids_and_names(monkeypatch):
    settings = Settings(
        THE_ODDS_API_ENABLED=True,
        THE_ODDS_API_KEY='test-key',
        PROVIDER_HTTP_MAX_RETRIES=0,
        PROVIDER_HTTP_RETRY_BACKOFF_SECONDS=0.0,
    )
    provider = TheOddsApiProvider(settings)

    requested_urls: list[str] = []
    requested_params: list[dict[str, object] | None] = []

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def get(self, url, params=None):  # noqa: ANN001, ANN002
            text = str(url)
            requested_urls.append(text)
            requested_params.append(params)
            if '/sports/soccer_spain_la_liga/events' in text:
                return _response(
                    200,
                    [
                        {
                            'id': 'evt-1',
                            'home_team': 'Real Madrid',
                            'away_team': 'Barcelona',
                            'commence_time': '2026-03-10T20:00:00Z',
                            'sport_title': 'Soccer - Spain La Liga',
                        }
                    ],
                )
            return _response(200, [])

    monkeypatch.setattr('app.providers.the_odds_api_provider.httpx.Client', FakeClient)

    events = provider.fetch_events(
        limit=50,
        competitions={'PD'},
        date_from=datetime(2026, 3, 10, 0, 0, tzinfo=timezone.utc),
        date_to=datetime(2026, 3, 11, 0, 0, tzinfo=timezone.utc),
    )
    assert len(events) == 1
    assert events[0].event_id == 'soccer_spain_la_liga:evt-1'
    assert events[0].home_team_name == 'Real Madrid'
    assert events[0].away_team_name == 'Barcelona'
    assert requested_urls == ['https://api.the-odds-api.com/v4/sports/soccer_spain_la_liga/events']
    assert requested_params
    assert 'commenceTimeFrom' in (requested_params[0] or {})
    assert str((requested_params[0] or {}).get('commenceTimeFrom', '')).endswith('Z')
    assert '+00:00' not in str((requested_params[0] or {}).get('commenceTimeFrom', ''))
    assert 'commenceTimeTo' not in (requested_params[0] or {})
    assert 'from' not in (requested_params[0] or {})
    assert 'to' not in (requested_params[0] or {})


def test_the_odds_api_provider_fetch_events_supports_world_cup_sport_key(monkeypatch):
    settings = Settings(
        THE_ODDS_API_ENABLED=True,
        THE_ODDS_API_KEY='test-key',
        PROVIDER_HTTP_MAX_RETRIES=0,
        PROVIDER_HTTP_RETRY_BACKOFF_SECONDS=0.0,
    )
    provider = TheOddsApiProvider(settings)

    requested_urls: list[str] = []

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def get(self, url, params=None):  # noqa: ANN001, ANN002
            requested_urls.append(str(url))
            return _response(200, [])

    monkeypatch.setattr('app.providers.the_odds_api_provider.httpx.Client', FakeClient)

    events = provider.fetch_events(competitions={'WC'})

    assert events == []
    assert requested_urls == ['https://api.the-odds-api.com/v4/sports/soccer_fifa_world_cup/events']


def test_the_odds_api_provider_fetch_all_odds_for_event_parses_markets(monkeypatch):
    settings = Settings(
        THE_ODDS_API_ENABLED=True,
        THE_ODDS_API_KEY='test-key',
        PROVIDER_HTTP_MAX_RETRIES=0,
        PROVIDER_HTTP_RETRY_BACKOFF_SECONDS=0.0,
    )
    provider = TheOddsApiProvider(settings)

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def get(self, url, params=None):  # noqa: ANN001, ANN002
            text = str(url)
            if '/sports/soccer_spain_la_liga/events/evt-1/odds' in text:
                return _response(
                    200,
                    {
                        'bookmakers': [
                            {
                                'key': 'betfair_ex_eu',
                                'title': 'Betfair',
                                'last_update': '2026-03-10T19:40:00Z',
                                'markets': [
                                    {
                                        'key': 'h2h',
                                        'outcomes': [
                                            {'name': 'Real Madrid', 'price': 1.8},
                                            {'name': 'Draw', 'price': 3.5},
                                            {'name': 'Barcelona', 'price': 4.1},
                                        ],
                                    },
                                    {
                                        'key': 'totals',
                                        'outcomes': [
                                            {'name': 'Over', 'price': 1.95, 'point': 2.5},
                                            {'name': 'Under', 'price': 1.85, 'point': 2.5},
                                            {'name': 'Over', 'price': 1.40, 'point': 0.5},
                                            {'name': 'Under', 'price': 2.70, 'point': 0.5},
                                        ],
                                    },
                                    {
                                        'key': 'btts',
                                        'outcomes': [
                                            {'name': 'Yes', 'price': 1.72},
                                            {'name': 'No', 'price': 2.08},
                                        ],
                                    },
                                    {
                                        'key': 'double_chance',
                                        'outcomes': [
                                            {'name': 'Real Madrid or Draw', 'price': 1.22},
                                            {'name': 'Barcelona or Draw', 'price': 2.05},
                                            {'name': 'Real Madrid or Barcelona', 'price': 1.28},
                                        ],
                                    },
                                ],
                            }
                        ]
                    },
                )
            if '/sports/soccer_spain_la_liga/events' in text:
                return _response(
                    200,
                    [
                        {
                            'id': 'evt-1',
                            'home_team': 'Real Madrid',
                            'away_team': 'Barcelona',
                            'commence_time': '2026-03-10T20:00:00Z',
                            'sport_title': 'Soccer - Spain La Liga',
                        }
                    ],
                )
            return _response(200, [])

    monkeypatch.setattr('app.providers.the_odds_api_provider.httpx.Client', FakeClient)
    events = provider.fetch_events(limit=20)
    assert len(events) == 1

    lines = provider.fetch_all_odds_for_event(
        events[0].event_id,
        bookmaker='betfair',
        requested_market_keys={'MATCH_RESULT', 'OU_2_5', 'BTTS', 'DOUBLE_CHANCE'},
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
    assert ('OU_0_5', 'OVER') not in market_selection
