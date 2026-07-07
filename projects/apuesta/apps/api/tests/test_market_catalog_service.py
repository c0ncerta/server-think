from __future__ import annotations

from app.core.settings import Settings
from app.services.market_catalog_service import build_market_catalog, default_market_readiness_evidence


def test_market_catalog_defaults_keep_experimental_disabled() -> None:
    payload = build_market_catalog(settings=Settings(), include_experimental=True)
    items = payload['items']

    production = [row for row in items if row['support_level'] == 'production']
    experimental = [row for row in items if row['support_level'] == 'experimental']
    by_key = {row['key']: row for row in items}

    assert payload['experimental_markets_enabled'] is True
    assert len(production) == 8
    assert len(experimental) == 2
    assert all(row['enabled'] is True for row in production)
    assert all(row['configured_enabled'] is True for row in production)
    assert all(row['enabled'] is True for row in experimental)
    assert all(row['configured_enabled'] is True for row in experimental)
    assert all(row['activation_reason'] == 'experimental_enabled_by_config' for row in experimental)
    assert by_key['OU_2_5']['readiness']['ready_for_activation'] is True
    assert by_key['OU_2_5']['readiness']['all_gates_ready'] is True
    assert by_key['OU_2_5']['readiness']['blockers'] == []
    assert by_key['OU_2_5']['readiness']['evidence'] == default_market_readiness_evidence()
    assert by_key['CORNERS_OU_9_5']['readiness']['all_gates_ready'] is False
    assert by_key['CORNERS_OU_9_5']['readiness']['ready_for_activation'] is False
    assert by_key['CORNERS_OU_9_5']['readiness']['ingestion']['reason'] == 'no_ingestion_evidence_for_market'
    assert by_key['CORNERS_OU_9_5']['readiness']['pricing']['reason'] == 'no_pricing_evidence_for_market'
    assert by_key['CORNERS_OU_9_5']['readiness']['settlement']['reason'] == 'no_settlement_evidence_for_market'
    assert by_key['CORNERS_OU_9_5']['readiness']['evidence'] == default_market_readiness_evidence()
    assert 'no_ingestion_evidence_for_market' in by_key['CORNERS_OU_9_5']['readiness']['blockers']
    assert 'no_pricing_evidence_for_market' in by_key['CORNERS_OU_9_5']['readiness']['blockers']
    assert 'no_settlement_evidence_for_market' in by_key['CORNERS_OU_9_5']['readiness']['blockers']
    assert 'activation::experimental_enabled_by_config' not in by_key['CORNERS_OU_9_5']['readiness']['blockers']


def test_market_catalog_include_experimental_false_returns_only_production() -> None:
    payload = build_market_catalog(settings=Settings(), include_experimental=False)
    items = payload['items']
    assert len(items) == 8
    assert all(row['support_level'] == 'production' for row in items)
    assert all(row['readiness']['ready_for_activation'] is True for row in items)


def test_market_catalog_enables_only_configured_experimental_markets() -> None:
    settings = Settings(
        EXPERIMENTAL_MARKETS_ENABLED=True,
        EXPERIMENTAL_MARKETS=' corners_ou_9_5 ',
    )
    payload = build_market_catalog(settings=settings, include_experimental=True)
    by_key = {row['key']: row for row in payload['items']}

    assert payload['experimental_markets_enabled'] is True
    assert payload['configured_experimental_markets'] == ['CORNERS_OU_9_5']
    assert by_key['CORNERS_OU_9_5']['configured_enabled'] is True
    assert by_key['CORNERS_OU_9_5']['configured_activation_reason'] == 'experimental_enabled_by_config'
    assert by_key['CORNERS_OU_9_5']['enabled'] is True
    assert by_key['CORNERS_OU_9_5']['activation_reason'] == 'experimental_enabled_by_config'
    assert by_key['CORNERS_OU_9_5']['readiness']['all_gates_ready'] is False
    assert by_key['CORNERS_OU_9_5']['readiness']['ready_for_activation'] is False
    assert by_key['CORNERS_OU_9_5']['readiness']['blockers'] == [
        'no_ingestion_evidence_for_market',
        'no_pricing_evidence_for_market',
        'no_settlement_evidence_for_market',
    ]
    assert 'activation::experimental_enabled_by_config' not in by_key['CORNERS_OU_9_5']['readiness']['blockers']
    assert by_key['CARDS_OU_4_5']['configured_enabled'] is False
    assert by_key['CARDS_OU_4_5']['enabled'] is False
    assert by_key['CARDS_OU_4_5']['activation_reason'] == 'market_not_listed_in_experimental_config'
    assert by_key['CARDS_OU_4_5']['readiness']['ready_for_activation'] is False
    assert 'activation::market_not_listed_in_experimental_config' in by_key['CARDS_OU_4_5']['readiness']['blockers']


def test_market_catalog_experimental_readiness_can_be_enabled_by_evidence() -> None:
    settings = Settings(
        EXPERIMENTAL_MARKETS_ENABLED=True,
        EXPERIMENTAL_MARKETS='corners_ou_9_5',
    )
    payload = build_market_catalog(
        settings=settings,
        include_experimental=True,
        readiness_evidence={
            'corners_ou_9_5': {
                'ingest_runs_with_market_payload': 4,
                'ingest_runs_with_market_snapshots': 3,
                'pricing_runs_with_market': 2,
                'settlement_runs_with_market': 1,
            }
        },
    )
    by_key = {row['key']: row for row in payload['items']}
    corners_readiness = by_key['CORNERS_OU_9_5']['readiness']

    assert by_key['CORNERS_OU_9_5']['configured_enabled'] is True
    assert by_key['CORNERS_OU_9_5']['enabled'] is True
    assert by_key['CORNERS_OU_9_5']['activation_reason'] == 'experimental_enabled_by_readiness_policy'
    assert corners_readiness['all_gates_ready'] is True
    assert corners_readiness['ready_for_activation'] is True
    assert corners_readiness['blockers'] == []
    assert corners_readiness['ingestion']['reason'] == 'evidence_ingestion_snapshots_observed'
    assert corners_readiness['pricing']['reason'] == 'evidence_pricing_pipeline_observed'
    assert corners_readiness['settlement']['reason'] == 'evidence_settlement_observed'
    assert corners_readiness['evidence']['ingest_runs_with_market_payload'] == 4
    assert corners_readiness['evidence']['ingest_runs_with_market_snapshots'] == 3
    assert corners_readiness['evidence']['pricing_runs_with_market'] == 2
    assert corners_readiness['evidence']['settlement_runs_with_market'] == 1
