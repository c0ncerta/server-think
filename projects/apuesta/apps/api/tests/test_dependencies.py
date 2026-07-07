from __future__ import annotations

from unittest.mock import patch

import pytest
from fastapi import HTTPException

from app.core.settings import Settings
from app.dependencies import get_ingest_service, verify_internal_service


class _FakeProvider:
    def __init__(self, label: str) -> None:
        self.label = label
        self.rate_limited = False
        self.consecutive_failures = 0
        self.circuit_open = False


class _FakeIngestService:
    def __init__(self, *_args, odds_secondary_providers=None, **_kwargs) -> None:  # noqa: ANN001
        self.secondary_providers = list(odds_secondary_providers or [])


def _settings(**overrides: object) -> Settings:
    return Settings(
        FOOTBALL_DATA_TOKEN='football-token',
        ODDS_API_IO_KEY='odds-api-io-key',
        **overrides,
    )


def test_get_ingest_service_auto_enables_secondary_providers_with_credentials() -> None:
    get_ingest_service.cache_clear()
    with (
        patch('app.dependencies.get_settings', return_value=_settings(THE_ODDS_API_KEY='the-odds-key', ODDSPAPI_KEY='oddspapi-key')),
        patch('app.dependencies.FootballDataProvider', return_value=_FakeProvider('football')),
        patch('app.dependencies.OddsApiIOProvider', return_value=_FakeProvider('odds-api-io')),
        patch('app.dependencies.TheOddsApiProvider', return_value=_FakeProvider('the-odds-api')),
        patch('app.dependencies.OddsPapiProvider', return_value=_FakeProvider('oddspapi')),
        patch('app.dependencies.UnderstatProvider', return_value=None),
        patch('app.dependencies.SportmonksProvider', return_value=None),
        patch('app.dependencies.IngestService', _FakeIngestService),
    ):
        service = get_ingest_service()

    assert [name for name, _provider in service.secondary_providers] == [
        'the-odds-api.com',
        'oddspapi.com',
    ]
    get_ingest_service.cache_clear()


def test_get_ingest_service_respects_explicit_disable_flags_even_with_credentials() -> None:
    get_ingest_service.cache_clear()
    with (
        patch(
            'app.dependencies.get_settings',
            return_value=_settings(
                THE_ODDS_API_KEY='the-odds-key',
                ODDSPAPI_KEY='oddspapi-key',
                THE_ODDS_API_ENABLED=False,
                ODDSPAPI_ENABLED=False,
            ),
        ),
        patch('app.dependencies.FootballDataProvider', return_value=_FakeProvider('football')),
        patch('app.dependencies.OddsApiIOProvider', return_value=_FakeProvider('odds-api-io')),
        patch('app.dependencies.TheOddsApiProvider', return_value=_FakeProvider('the-odds-api')),
        patch('app.dependencies.OddsPapiProvider', return_value=_FakeProvider('oddspapi')),
        patch('app.dependencies.UnderstatProvider', return_value=None),
        patch('app.dependencies.SportmonksProvider', return_value=None),
        patch('app.dependencies.IngestService', _FakeIngestService),
    ):
        service = get_ingest_service()

    assert service.secondary_providers == []
    get_ingest_service.cache_clear()


def test_verify_internal_service_accepts_matching_token() -> None:
    with patch('app.dependencies.get_settings', return_value=Settings(INTERNAL_SERVICE_TOKEN='internal-secret')):
        verify_internal_service(x_internal_service_token='internal-secret')


def test_verify_internal_service_rejects_missing_token() -> None:
    with patch('app.dependencies.get_settings', return_value=Settings(INTERNAL_SERVICE_TOKEN='internal-secret')):
        with pytest.raises(HTTPException) as exc:
            verify_internal_service(x_internal_service_token='')

    assert exc.value.status_code == 401
