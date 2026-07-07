from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.settings import Settings
from app.models import EvaluationReport, IngestDiagnosticsRun


@dataclass(frozen=True, slots=True)
class MarketDefinition:
    key: str
    label: str
    group: str
    selections: tuple[str, ...]
    requires_line: bool
    default_line: float | None
    support_level: str


PRODUCTION_MARKETS: tuple[MarketDefinition, ...] = (
    MarketDefinition(
        key='OU_1_5',
        label='Goals Over/Under 1.5',
        group='goals',
        selections=('OVER', 'UNDER'),
        requires_line=True,
        default_line=1.5,
        support_level='production',
    ),
    MarketDefinition(
        key='OU_2_5',
        label='Goals Over/Under 2.5',
        group='goals',
        selections=('OVER', 'UNDER'),
        requires_line=True,
        default_line=2.5,
        support_level='production',
    ),
    MarketDefinition(
        key='OU_3_5',
        label='Goals Over/Under 3.5',
        group='goals',
        selections=('OVER', 'UNDER'),
        requires_line=True,
        default_line=3.5,
        support_level='production',
    ),
    MarketDefinition(
        key='MATCH_RESULT',
        label='Match Result 1X2',
        group='result',
        selections=('HOME', 'DRAW', 'AWAY'),
        requires_line=False,
        default_line=None,
        support_level='production',
    ),
    MarketDefinition(
        key='BTTS',
        label='Both Teams To Score',
        group='goals',
        selections=('YES', 'NO'),
        requires_line=False,
        default_line=None,
        support_level='production',
    ),
    MarketDefinition(
        key='OU_0_5',
        label='Goals Over/Under 0.5',
        group='goals',
        selections=('OVER', 'UNDER'),
        requires_line=True,
        default_line=0.5,
        support_level='production',
    ),
    MarketDefinition(
        key='OU_4_5',
        label='Goals Over/Under 4.5',
        group='goals',
        selections=('OVER', 'UNDER'),
        requires_line=True,
        default_line=4.5,
        support_level='production',
    ),
    MarketDefinition(
        key='DOUBLE_CHANCE',
        label='Double Chance',
        group='result',
        selections=('HOME_DRAW', 'DRAW_AWAY', 'HOME_AWAY'),
        requires_line=False,
        default_line=None,
        support_level='production',
    ),
)


EXPERIMENTAL_MARKETS: tuple[MarketDefinition, ...] = (
    MarketDefinition(
        key='CORNERS_OU_9_5',
        label='Corners Over/Under 9.5',
        group='corners',
        selections=('OVER', 'UNDER'),
        requires_line=True,
        default_line=9.5,
        support_level='experimental',
    ),
    MarketDefinition(
        key='CARDS_OU_4_5',
        label='Cards Over/Under 4.5',
        group='cards',
        selections=('OVER', 'UNDER'),
        requires_line=True,
        default_line=4.5,
        support_level='experimental',
    ),
)


def _parse_csv_upper(value: str) -> set[str]:
    return {item.strip().upper() for item in value.split(',') if item.strip()}


READINESS_EVIDENCE_KEYS: tuple[str, ...] = (
    'ingest_runs_with_market_payload',
    'ingest_runs_with_market_snapshots',
    'pricing_runs_with_market',
    'settlement_runs_with_market',
    'dry_run_reports_with_market',
    'dry_run_reports_with_candidates',
    'dry_run_reports_with_settlement_stub',
)


def default_market_readiness_evidence() -> dict[str, int]:
    return {key: 0 for key in READINESS_EVIDENCE_KEYS}


def _market_diag_segment(raw: str) -> str:
    return ''.join(ch if ch.isalnum() else '_' for ch in raw.strip().lower())


def _coerce_non_negative_int(value: Any) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return 0
    return max(0, parsed)


def collect_market_readiness_evidence(
    db: Session,
    *,
    ingest_runs_limit: int = 30,
    eval_reports_limit: int = 30,
) -> dict[str, dict[str, int]]:
    evidence_by_market = {
        market.key: default_market_readiness_evidence()
        for market in EXPERIMENTAL_MARKETS
    }
    if not evidence_by_market:
        return {}

    ingest_rows = db.scalars(
        select(IngestDiagnosticsRun)
        .order_by(IngestDiagnosticsRun.created_at.desc())
        .limit(max(1, ingest_runs_limit))
    ).all()
    for row in ingest_rows:
        diagnostics = row.diagnostics_payload if isinstance(row.diagnostics_payload, dict) else {}
        odds_metrics = diagnostics.get('odds-api.io') if isinstance(diagnostics.get('odds-api.io'), dict) else {}
        for market_key, evidence in evidence_by_market.items():
            segment = _market_diag_segment(market_key)
            if _coerce_non_negative_int(odds_metrics.get(f'events_with_market__{segment}')) > 0:
                evidence['ingest_runs_with_market_payload'] += 1
            if _coerce_non_negative_int(odds_metrics.get(f'odds_snapshots_inserted_market__{segment}')) > 0:
                evidence['ingest_runs_with_market_snapshots'] += 1

    eval_rows = db.scalars(
        select(EvaluationReport)
        .where(EvaluationReport.report_type == 'structure_penalty_eval')
        .order_by(EvaluationReport.created_at.desc())
        .limit(max(1, eval_reports_limit))
    ).all()
    for row in eval_rows:
        payload = row.report_payload if isinstance(row.report_payload, dict) else {}
        by_market = payload.get('by_market') if isinstance(payload.get('by_market'), dict) else {}
        for market_key, evidence in evidence_by_market.items():
            market_stats = by_market.get(market_key) if isinstance(by_market.get(market_key), dict) else {}
            if _coerce_non_negative_int(market_stats.get('picks')) > 0:
                evidence['pricing_runs_with_market'] += 1

        dry_run = payload.get('experimental_dry_run') if isinstance(payload.get('experimental_dry_run'), dict) else {}
        configured_markets = {
            str(item).strip().upper()
            for item in (dry_run.get('configured_markets') if isinstance(dry_run.get('configured_markets'), list) else [])
            if str(item).strip()
        }
        dry_run_candidates = _coerce_non_negative_int(dry_run.get('candidates'))
        dry_run_settled = _coerce_non_negative_int(dry_run.get('settled'))
        dry_run_skip = dry_run.get('skip_reasons') if isinstance(dry_run.get('skip_reasons'), dict) else {}
        dry_run_stub_hits = _coerce_non_negative_int(
            dry_run_skip.get('experimental_market_settlement_not_implemented')
        )
        for market_key in configured_markets:
            evidence = evidence_by_market.get(market_key)
            if evidence is None:
                continue
            evidence['dry_run_reports_with_market'] += 1
            if dry_run_candidates > 0:
                evidence['dry_run_reports_with_candidates'] += 1
            if dry_run_settled > 0:
                evidence['settlement_runs_with_market'] += 1
            if dry_run_stub_hits > 0:
                evidence['dry_run_reports_with_settlement_stub'] += 1

    return evidence_by_market


def _normalize_readiness_evidence(value: Any) -> dict[str, int]:
    evidence = default_market_readiness_evidence()
    if not isinstance(value, dict):
        return evidence
    for key in READINESS_EVIDENCE_KEYS:
        evidence[key] = _coerce_non_negative_int(value.get(key))
    return evidence


def _build_market_readiness(
    *,
    support_level: str,
    enabled: bool,
    activation_reason: str,
    evidence: dict[str, int] | None = None,
) -> dict[str, Any]:
    normalized_evidence = _normalize_readiness_evidence(evidence)

    if support_level == 'production':
        gates = {
            'ingestion': {'ready': True, 'reason': 'production_supported'},
            'pricing': {'ready': True, 'reason': 'production_supported'},
            'settlement': {'ready': True, 'reason': 'production_supported'},
        }
    else:
        snapshots_runs = normalized_evidence['ingest_runs_with_market_snapshots']
        payload_runs = normalized_evidence['ingest_runs_with_market_payload']
        pricing_runs = normalized_evidence['pricing_runs_with_market']
        settlement_runs = normalized_evidence['settlement_runs_with_market']
        settlement_stub_runs = normalized_evidence['dry_run_reports_with_settlement_stub']

        if snapshots_runs > 0:
            ingestion_gate = {'ready': True, 'reason': 'evidence_ingestion_snapshots_observed'}
        elif payload_runs > 0:
            ingestion_gate = {'ready': False, 'reason': 'evidence_ingestion_payload_without_snapshots'}
        else:
            ingestion_gate = {'ready': False, 'reason': 'no_ingestion_evidence_for_market'}

        if pricing_runs > 0:
            pricing_gate = {'ready': True, 'reason': 'evidence_pricing_pipeline_observed'}
        else:
            pricing_gate = {'ready': False, 'reason': 'no_pricing_evidence_for_market'}

        if settlement_runs > 0:
            settlement_gate = {'ready': True, 'reason': 'evidence_settlement_observed'}
        elif settlement_stub_runs > 0:
            settlement_gate = {'ready': False, 'reason': 'settlement_stub_observed_in_dry_run'}
        else:
            settlement_gate = {'ready': False, 'reason': 'no_settlement_evidence_for_market'}

        gates = {
            'ingestion': ingestion_gate,
            'pricing': pricing_gate,
            'settlement': settlement_gate,
        }

    all_gates_ready = all(bool(gate['ready']) for gate in gates.values())
    blockers = [str(gate['reason']) for gate in gates.values() if not bool(gate['ready'])]
    if not enabled:
        blockers.append(f'activation::{activation_reason}')

    return {
        'ingestion': gates['ingestion'],
        'pricing': gates['pricing'],
        'settlement': gates['settlement'],
        'all_gates_ready': all_gates_ready,
        'ready_for_activation': bool(enabled and all_gates_ready),
        'blockers': sorted({blocker for blocker in blockers if blocker}),
        'evidence': normalized_evidence,
    }


def _effective_activation_reason(
    *,
    configured_enabled: bool,
    configured_reason: str,
    readiness: dict[str, Any],
) -> str:
    if not configured_enabled:
        return configured_reason
    if bool(readiness.get('ready_for_activation')):
        return 'experimental_enabled_by_readiness_policy'
    return 'experimental_enabled_by_config'


def build_market_catalog(
    *,
    settings: Settings,
    include_experimental: bool = True,
    readiness_evidence: dict[str, dict[str, int]] | None = None,
) -> dict[str, Any]:
    configured_experimental = _parse_csv_upper(settings.EXPERIMENTAL_MARKETS)
    experimental_enabled = bool(settings.EXPERIMENTAL_MARKETS_ENABLED)
    evidence_by_market = {
        str(key).strip().upper(): _normalize_readiness_evidence(value)
        for key, value in (readiness_evidence or {}).items()
        if isinstance(key, str) and key.strip()
    }
    items: list[dict[str, Any]] = []

    for market in PRODUCTION_MARKETS:
        configured_enabled = True
        configured_reason = 'production_supported'
        readiness = _build_market_readiness(
            support_level=market.support_level,
            enabled=configured_enabled,
            activation_reason=configured_reason,
            evidence=evidence_by_market.get(market.key),
        )
        items.append(
            {
                'key': market.key,
                'label': market.label,
                'group': market.group,
                'support_level': market.support_level,
                'selections': list(market.selections),
                'requires_line': market.requires_line,
                'default_line': market.default_line,
                'configured_enabled': configured_enabled,
                'configured_activation_reason': configured_reason,
                'enabled': True,
                'activation_reason': configured_reason,
                'readiness': readiness,
            }
        )

    if include_experimental:
        for market in EXPERIMENTAL_MARKETS:
            configured_enabled = experimental_enabled and market.key in configured_experimental
            if configured_enabled:
                configured_reason = 'experimental_enabled_by_config'
            elif not experimental_enabled:
                configured_reason = 'experimental_feature_flag_disabled'
            else:
                configured_reason = 'market_not_listed_in_experimental_config'
            readiness = _build_market_readiness(
                support_level=market.support_level,
                enabled=configured_enabled,
                activation_reason=configured_reason,
                evidence=evidence_by_market.get(market.key),
            )
            enabled = configured_enabled
            activation_reason = _effective_activation_reason(
                configured_enabled=configured_enabled,
                configured_reason=configured_reason,
                readiness=readiness,
            )
            items.append(
                {
                    'key': market.key,
                    'label': market.label,
                    'group': market.group,
                    'support_level': market.support_level,
                    'selections': list(market.selections),
                    'requires_line': market.requires_line,
                    'default_line': market.default_line,
                    'configured_enabled': configured_enabled,
                    'configured_activation_reason': configured_reason,
                    'enabled': enabled,
                    'activation_reason': activation_reason,
                    'readiness': readiness,
                }
            )

    return {
        'generated_at': datetime.now(timezone.utc),
        'experimental_markets_enabled': experimental_enabled,
        'configured_experimental_markets': sorted(configured_experimental),
        'items': items,
    }
