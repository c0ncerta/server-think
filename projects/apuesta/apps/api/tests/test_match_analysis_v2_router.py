from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import patch

from app.core.settings import Settings
from app.routers.match_analysis_v2 import (
    _build_match_odds_availability,
    _filter_match_odds_by_bookmaker,
    provider_status,
)
from app.schemas import BookmakerKey
from app.services.pricing_service import BookmakerOddsInfo


def _odds(bookmaker: str, odds: float) -> BookmakerOddsInfo:
    return BookmakerOddsInfo(
        bookmaker=bookmaker,
        odds=odds,
        captured_at=datetime(2026, 3, 9, 12, 0, tzinfo=timezone.utc),
        source='api',
    )


def test_filter_match_odds_by_bookmaker_keeps_only_selected_bookmaker() -> None:
    raw = {
        ('OU_2_5', 'OVER'): [_odds('stake', 2.01), _odds('winamax_es', 1.95)],
        ('OU_2_5', 'UNDER'): [_odds('stake', 1.80), _odds('winamax_es', 1.88)],
        ('BTTS', 'YES'): [_odds('stake', 1.92)],
    }

    filtered = _filter_match_odds_by_bookmaker(raw, 'stake')

    assert set(filtered.keys()) == {('OU_2_5', 'OVER'), ('OU_2_5', 'UNDER'), ('BTTS', 'YES')}
    assert all(info.bookmaker == 'stake' for infos in filtered.values() for info in infos)


def test_filter_match_odds_by_bookmaker_drops_keys_without_selected_bookmaker() -> None:
    raw = {
        ('MATCH_RESULT', 'HOME'): [_odds('winamax_es', 2.20)],
        ('MATCH_RESULT', 'DRAW'): [_odds('winamax_es', 3.10)],
        ('MATCH_RESULT', 'AWAY'): [_odds('winamax_es', 3.55)],
    }

    filtered = _filter_match_odds_by_bookmaker(raw, 'betfair')
    assert filtered == {}


def test_build_match_odds_availability_marks_missing_requested_bookmaker() -> None:
    all_match_odds = {
        ('OU_2_5', 'OVER'): [_odds('betfair', 2.20)],
        ('OU_2_5', 'UNDER'): [_odds('betfair', 1.72)],
    }

    availability = _build_match_odds_availability(
        requested_bookmaker=BookmakerKey.stake,
        all_match_odds=all_match_odds,
        selected_match_odds={},
    )

    assert availability.status == 'missing_requested_bookmaker'
    assert availability.available_bookmakers == ['betfair']
    assert availability.available_markets == ['OU_2_5']


def test_build_match_odds_availability_marks_missing_supported_markets() -> None:
    all_match_odds = {
        ('CORNERS_OU_9_5', 'OVER'): [_odds('stake', 1.95)],
        ('CORNERS_OU_9_5', 'UNDER'): [_odds('stake', 1.85)],
    }
    selected = _filter_match_odds_by_bookmaker(all_match_odds, 'stake')

    availability = _build_match_odds_availability(
        requested_bookmaker=BookmakerKey.stake,
        all_match_odds=all_match_odds,
        selected_match_odds=selected,
    )

    assert availability.status == 'missing_supported_markets'
    assert availability.available_markets == ['CORNERS_OU_9_5']


def test_build_match_odds_availability_marks_missing_all_odds() -> None:
    availability = _build_match_odds_availability(
        requested_bookmaker=BookmakerKey.stake,
        all_match_odds={},
        selected_match_odds={},
    )

    assert availability.status == 'missing_all_odds'
    assert availability.available_bookmakers == []


def test_provider_status_includes_configured_enabled_and_reason_flags() -> None:
    settings = Settings(
        FOOTBALL_DATA_TOKEN='football-token',
        ODDS_API_IO_KEY='primary-key',
        THE_ODDS_API_KEY='secondary-key',
        ODDSPAPI_KEY='',
        ODDSPAPI_ENABLED=True,
    )
    fake_service = SimpleNamespace(
        _odds_provider=SimpleNamespace(rate_limited=False, consecutive_failures=1, circuit_open=False),
        _iter_secondary_providers=lambda: iter([
            ('the-odds-api.com', SimpleNamespace(rate_limited=True, consecutive_failures=2, circuit_open=True)),
        ]),
    )

    with (
        patch('app.routers.match_analysis_v2.get_settings', return_value=settings),
        patch('app.routers.match_analysis_v2.get_ingest_service', return_value=fake_service),
    ):
        payload = provider_status()

    assert payload.provider == 'odds-api.io'
    assert payload.configured is True
    assert payload.enabled is True
    assert payload.reason_disabled is None
    assert payload.secondary_providers[0].provider == 'the-odds-api.com'
    assert payload.secondary_providers[0].configured is True
    assert payload.secondary_providers[0].enabled is True
    assert payload.secondary_providers[0].reason_disabled is None
    assert payload.secondary_providers[0].rate_limited is True
    assert payload.secondary_providers[1].provider == 'oddspapi.com'
    assert payload.secondary_providers[1].configured is False
    assert payload.secondary_providers[1].enabled is False
    assert payload.secondary_providers[1].reason_disabled == 'missing_key'
