"""Unified match analysis endpoint.

Full pricing breakdown with model/market/blended probabilities,
composite filtering, and risk-adjusted staking.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session, aliased

from app.core.settings import get_settings
from app.database import get_db
from app.dependencies import get_ingest_service
from app.models import Bankroll, Competition, Match, MatchStatus, Team
from app.schemas import (
    BookmakerKey,
    CompetitionCode,
    EnhancedMarketOpportunityItem,
    EnhancedMatchAnalysisItem,
    EnhancedMatchAnalysisResponse,
    MatchModelInfo,
    MatchOddsAvailability,
    PricingInfo,
    ProviderHealthResponse,
    ProviderStatusResponse,
    RiskInfo,
)
from app.services.filter_service import evaluate_filter
from app.services.modeling_service import compute_full_probabilities_enhanced_batch
from app.services.pricing_service import (
    BookmakerOddsInfo,
    compute_all_pricing_for_match,
    get_all_bookmaker_odds_for_matches,
)
from app.services.risk_service import compute_risk_adjusted_stake
from app.services.common import confidence_label
from app.utils import to_utc

logger = logging.getLogger(__name__)

router = APIRouter(prefix='/api/v1', tags=['match-analysis'])

_MATCH_ANALYSIS_SUPPORTED_MARKETS = {
    'OU_0_5',
    'OU_1_5',
    'OU_2_5',
    'OU_3_5',
    'OU_4_5',
    'MATCH_RESULT',
    'BTTS',
    'DOUBLE_CHANCE',
}

_BOOKMAKER_LABELS = {
    'stake': 'Stake',
    'betfair': 'Betfair',
    'winamax_es': 'Winamax.es (manual)',
}


def _format_bookmaker_label(bookmaker: str) -> str:
    normalized = bookmaker.strip().lower()
    return _BOOKMAKER_LABELS.get(normalized, bookmaker)


def _build_match_odds_availability(
    *,
    requested_bookmaker: BookmakerKey,
    all_match_odds: dict[tuple[str, str], list[BookmakerOddsInfo]],
    selected_match_odds: dict[tuple[str, str], list[BookmakerOddsInfo]],
) -> MatchOddsAvailability:
    selected_market_keys = {
        market_key
        for (market_key, _selection) in selected_match_odds.keys()
    }
    selected_supported_markets = sorted(
        market_key for market_key in selected_market_keys if market_key in _MATCH_ANALYSIS_SUPPORTED_MARKETS
    )

    all_supported_bookmakers = sorted(
        {
            info.bookmaker
            for (market_key, _selection), infos in all_match_odds.items()
            if market_key in _MATCH_ANALYSIS_SUPPORTED_MARKETS
            for info in infos
        }
    )
    all_supported_markets = sorted(
        {
            market_key
            for (market_key, _selection) in all_match_odds.keys()
            if market_key in _MATCH_ANALYSIS_SUPPORTED_MARKETS
        }
    )

    if selected_supported_markets:
        return MatchOddsAvailability(
            status='available',
            requested_bookmaker=requested_bookmaker.value,
            available_bookmakers=all_supported_bookmakers,
            available_markets=selected_supported_markets,
            message='Cuotas disponibles para el bookmaker seleccionado.',
        )

    requested_label = _format_bookmaker_label(requested_bookmaker.value)

    if selected_market_keys:
        return MatchOddsAvailability(
            status='missing_supported_markets',
            requested_bookmaker=requested_bookmaker.value,
            available_bookmakers=sorted({requested_bookmaker.value}),
            available_markets=sorted(selected_market_keys),
            message=f'{requested_label} tiene cuotas guardadas, pero no en los mercados soportados aqui.',
        )

    if all_supported_bookmakers:
        bookmaker_labels = ', '.join(_format_bookmaker_label(bookmaker) for bookmaker in all_supported_bookmakers)
        return MatchOddsAvailability(
            status='missing_requested_bookmaker',
            requested_bookmaker=requested_bookmaker.value,
            available_bookmakers=all_supported_bookmakers,
            available_markets=all_supported_markets,
            message=f'Sin cuotas guardadas de {requested_label} para este partido. Hay cuotas en: {bookmaker_labels}.',
        )

    if all_match_odds:
        return MatchOddsAvailability(
            status='missing_supported_markets',
            requested_bookmaker=requested_bookmaker.value,
            available_bookmakers=[],
            available_markets=sorted({market_key for (market_key, _selection) in all_match_odds.keys()}),
            message='Hay cuotas guardadas para este partido, pero no en los mercados soportados aqui.',
        )

    return MatchOddsAvailability(
        status='missing_all_odds',
        requested_bookmaker=requested_bookmaker.value,
        available_bookmakers=[],
        available_markets=[],
        message='No hay cuotas guardadas para este partido en la base.',
    )


def _build_provider_health(
    *,
    provider: str,
    configured: bool,
    requested_enabled: bool,
    runtime: object | None = None,
) -> ProviderHealthResponse:
    enabled = configured and requested_enabled
    reason_disabled: str | None = None
    if not configured:
        reason_disabled = 'missing_key'
    elif not requested_enabled:
        reason_disabled = 'disabled_by_flag'

    return ProviderHealthResponse(
        provider=provider,
        configured=configured,
        enabled=enabled,
        reason_disabled=reason_disabled,
        rate_limited=bool(getattr(runtime, 'rate_limited', False)),
        consecutive_failures=max(0, int(getattr(runtime, 'consecutive_failures', 0) or 0)),
        circuit_open=bool(getattr(runtime, 'circuit_open', False)),
    )


def _filter_match_odds_by_bookmaker(
    odds_by_market_selection: dict[tuple[str, str], list[BookmakerOddsInfo]],
    bookmaker: str,
) -> dict[tuple[str, str], list[BookmakerOddsInfo]]:
    """Return odds map restricted to one bookmaker."""
    selected = bookmaker.strip().lower()
    if not selected:
        return {}

    filtered: dict[tuple[str, str], list[BookmakerOddsInfo]] = {}
    for key, infos in odds_by_market_selection.items():
        kept = [info for info in infos if info.bookmaker.strip().lower() == selected]
        if kept:
            filtered[key] = kept
    return filtered


@router.get('/match-analysis', response_model=EnhancedMatchAnalysisResponse)
def get_match_analysis(
    competition: CompetitionCode,
    bookmaker: BookmakerKey = BookmakerKey.stake,
    from_dt: datetime | None = Query(default=None, alias='from'),
    to_dt: datetime | None = Query(default=None, alias='to'),
    db: Session = Depends(get_db),
) -> EnhancedMatchAnalysisResponse:
    """Enhanced multi-market analysis with pricing breakdown, composite filtering,
    and risk-adjusted staking."""
    settings = get_settings()
    now_utc = datetime.now(timezone.utc)
    range_from = to_utc(from_dt) if from_dt else now_utc
    range_to = to_utc(to_dt) if to_dt else (range_from + timedelta(days=7))

    if range_from >= range_to:
        raise HTTPException(status_code=422, detail="'from' must be earlier than 'to'.")

    home_team = aliased(Team)
    away_team = aliased(Team)

    stmt = (
        select(
            Match,
            home_team.official_name.label('home_name'),
            away_team.official_name.label('away_name'),
            Competition.code.label('competition_code'),
        )
        .join(Competition, Competition.id == Match.competition_id)
        .join(home_team, Match.home_team_id == home_team.id)
        .join(away_team, Match.away_team_id == away_team.id)
        .where(
            Competition.code == competition.value,
            Match.status == MatchStatus.SCHEDULED,
            Match.kickoff_utc >= range_from,
            Match.kickoff_utc <= range_to,
        )
        .order_by(Match.kickoff_utc.asc())
    )

    rows = db.execute(stmt).all()
    if not rows:
        return EnhancedMatchAnalysisResponse(
            matches=[],
            skipped_insufficient_data=0,
            model_name=settings.MODEL_NAME,
            xg_fallback_mode=settings.XG_FALLBACK_MODE,
        )

    matches_db = [row.Match for row in rows]
    match_ids = [m.id for m in matches_db]

    # Batch: enhanced probabilities with data quality
    probs_map = compute_full_probabilities_enhanced_batch(db, matches_db, settings)

    # Batch: fetch ALL bookmaker odds for consensus
    all_book_odds = get_all_bookmaker_odds_for_matches(db, match_ids=match_ids)

    bankroll_units = float(db.scalar(select(Bankroll.units).limit(1)) or 0.0)

    match_items: list[EnhancedMatchAnalysisItem] = []
    skipped_data = 0
    total_opps = 0
    total_skipped = 0

    for row in rows:
        match = row.Match
        enhanced = probs_map.get(match.id)

        # Matches without model data: include with empty model info
        if enhanced is None:
            skipped_data += 1
            match_items.append(
                EnhancedMatchAnalysisItem(
                    match_id=match.id,
                    kickoff_utc=match.kickoff_utc,
                    competition=CompetitionCode(row.competition_code),
                    home_team=row.home_name,
                    away_team=row.away_name,
                    model_name=settings.MODEL_NAME,
                    model=MatchModelInfo(
                        lambda_home=0.0,
                        lambda_away=0.0,
                        lambda_total=0.0,
                        basis='insufficient_data',
                    ),
                    odds_availability=MatchOddsAvailability(
                        status='missing_all_odds',
                        requested_bookmaker=bookmaker.value,
                        available_bookmakers=[],
                        available_markets=[],
                        message='No hay modelo disponible para este partido.',
                    ),
                    opportunities=[],
                    skipped_opportunities=[],
                    best_bet=None,
                    opportunities_count=0,
                )
            )
            continue

        probs, data_quality = enhanced
        all_match_odds = all_book_odds.get(match.id, {})
        match_book_odds = _filter_match_odds_by_bookmaker(
            all_match_odds,
            bookmaker.value,
        )
        odds_availability = _build_match_odds_availability(
            requested_bookmaker=bookmaker,
            all_match_odds=all_match_odds,
            selected_match_odds=match_book_odds,
        )

        # Matches without odds: include with model data but no opportunities
        if not match_book_odds:
            match_items.append(
                EnhancedMatchAnalysisItem(
                    match_id=match.id,
                    kickoff_utc=match.kickoff_utc,
                    competition=CompetitionCode(row.competition_code),
                    home_team=row.home_name,
                    away_team=row.away_name,
                    model_name=settings.MODEL_NAME,
                    model=MatchModelInfo(
                        lambda_home=round(probs.lambda_home, 4),
                        lambda_away=round(probs.lambda_away, 4),
                        lambda_total=round(probs.lambda_total, 4),
                        basis=probs.basis,
                    ),
                    odds_availability=odds_availability,
                    opportunities=[],
                    skipped_opportunities=[],
                    best_bet=None,
                    opportunities_count=0,
                )
            )
            continue

        # Compute full pricing for all selections
        pricing_results = compute_all_pricing_for_match(
            probs=probs,
            data_quality=data_quality,
            all_bookmaker_odds=match_book_odds,
            stale_hours=settings.FILTER_STALE_HOURS,
        )
        pricing_results = [
            pricing for pricing in pricing_results
            if pricing.market_key in _MATCH_ANALYSIS_SUPPORTED_MARKETS
        ]

        opportunities: list[EnhancedMarketOpportunityItem] = []
        skipped_opps: list[EnhancedMarketOpportunityItem] = []

        # Track exposure for risk caps within this match
        match_picks_count = 0
        match_exposure = 0.0

        # First pass: compute filter + pricing for all selections
        items_with_filter = []
        for pricing in pricing_results:
            filter_result = evaluate_filter(
                pricing,
                min_blended_edge=settings.FILTER_MIN_BLENDED_EDGE,
                min_data_quality=settings.FILTER_MIN_DATA_QUALITY,
                min_mapping_confidence=settings.FILTER_MIN_MAPPING_CONFIDENCE,
                min_source_completeness=settings.FILTER_MIN_SOURCE_COMPLETENESS,
                stale_hours=settings.FILTER_STALE_HOURS,
                reject_stale_single_book=settings.FILTER_REJECT_STALE_SINGLE_BOOK,
                max_model_market_divergence=settings.FILTER_MAX_MODEL_MARKET_DIVERGENCE,
            )
            items_with_filter.append((pricing, filter_result))
            if filter_result.passes:
                match_picks_count += 1

        # Second pass: risk-adjusted staking
        for pricing, filter_result in items_with_filter:
            # Compute risk-adjusted stake
            risk = compute_risk_adjusted_stake(
                p=pricing.blended_prob,
                odds=pricing.best_available_odds or 1.0,
                bankroll_units=bankroll_units,
                uncertainty_score=pricing.uncertainty_score,
                market_structure_penalty=filter_result.structure_penalty,
                kelly_frac=settings.KELLY_FRACTION,
                kelly_cap=settings.KELLY_CAP,
                cap_per_match=settings.RISK_CAP_PER_MATCH,
                cap_per_market=settings.RISK_CAP_PER_MARKET,
                cap_per_competition=settings.RISK_CAP_PER_COMPETITION,
                max_total_exposure=settings.RISK_MAX_TOTAL_EXPOSURE,
                current_match_exposure=match_exposure,
                same_match_pick_count=max(1, match_picks_count),
            )

            confidence = confidence_label(
                pricing.blended_edge,
                pricing.blended_prob,
                high_edge=settings.CONFIDENCE_HIGH_EDGE,
                high_prob=settings.CONFIDENCE_HIGH_PROB,
                medium_edge=settings.CONFIDENCE_MEDIUM_EDGE,
                medium_prob=settings.CONFIDENCE_MEDIUM_PROB,
            )

            item = EnhancedMarketOpportunityItem(
                market=pricing.market_key,
                selection=pricing.selection,
                line=pricing.line,
                pricing=PricingInfo(
                    model_prob=pricing.model_prob,
                    model_fair_odds=pricing.model_fair_odds,
                    market_prob_no_vig=pricing.market_prob_no_vig,
                    market_fair_odds=pricing.market_fair_odds,
                    best_available_odds=pricing.best_available_odds,
                    best_bookmaker=pricing.best_bookmaker,
                    consensus_prob=pricing.consensus_prob,
                    consensus_fair_odds=pricing.consensus_fair_odds,
                    num_bookmakers=pricing.num_bookmakers,
                    blended_prob=pricing.blended_prob,
                    blended_fair_odds=pricing.blended_fair_odds,
                    raw_edge=pricing.raw_edge,
                    blended_edge=pricing.blended_edge,
                    ev_model=pricing.ev_model,
                    ev_blended=pricing.ev_blended,
                    mispricing_score=pricing.mispricing_score,
                    uncertainty_score=pricing.uncertainty_score,
                    stale_odds_flag=pricing.stale_odds_flag,
                    odds_age_minutes=pricing.odds_age_minutes,
                    data_quality_score=pricing.data_quality_score,
                    mapping_confidence=pricing.mapping_confidence,
                    source_completeness=pricing.source_completeness,
                    sample_home=pricing.sample_home,
                    sample_away=pricing.sample_away,
                    sample_min=pricing.sample_min,
                    has_xg=pricing.has_xg,
                    shrinkage_applied=pricing.shrinkage_applied,
                    xg_fallback_applied=pricing.xg_fallback_applied,
                    goal_feature_quality=pricing.goal_feature_quality,
                    odds_source_mix=pricing.odds_source_mix,
                    manual_bookmakers=pricing.manual_bookmakers,
                    api_bookmakers=pricing.api_bookmakers,
                    market_reference_method=pricing.market_reference_method,
                    consensus_method=pricing.consensus_method,
                    incomplete_market_bookmakers=pricing.incomplete_market_bookmakers,
                    rationale=pricing.rationale,
                ),
                risk=RiskInfo(
                    kelly_raw=risk.kelly_raw,
                    kelly_adjusted=risk.kelly_adjusted,
                    kelly_capped=risk.kelly_capped,
                    stake_units=risk.stake_units,
                    market_structure_penalty=risk.market_structure_penalty,
                    cap_active=risk.cap_active,
                    cap_reasons=risk.cap_reasons,
                ),
                composite_score=filter_result.composite_score,
                risk_flags=filter_result.risk_flags,
                skip_reasons=filter_result.skip_reasons,
                confidence=confidence,
            )

            if filter_result.passes:
                opportunities.append(item)
                match_exposure += risk.kelly_capped
            else:
                skipped_opps.append(item)

        # Sort opportunities by composite score descending
        opportunities.sort(key=lambda x: x.composite_score, reverse=True)
        best = opportunities[0] if opportunities else None

        match_items.append(
            EnhancedMatchAnalysisItem(
                match_id=match.id,
                kickoff_utc=match.kickoff_utc,
                competition=CompetitionCode(row.competition_code),
                home_team=row.home_name,
                away_team=row.away_name,
                model_name=settings.MODEL_NAME,
                model=MatchModelInfo(
                    lambda_home=round(probs.lambda_home, 4),
                    lambda_away=round(probs.lambda_away, 4),
                    lambda_total=round(probs.lambda_total, 4),
                    basis=probs.basis,
                ),
                odds_availability=odds_availability,
                opportunities=opportunities,
                skipped_opportunities=skipped_opps,
                best_bet=best,
                opportunities_count=len(opportunities),
            )
        )
        total_opps += len(opportunities)
        total_skipped += len(skipped_opps)

    logger.info(
        'match_analysis_v2 competition=%s matches=%d opps=%d skipped_opps=%d skipped_data=%d model=%s',
        competition.value, len(match_items), total_opps, total_skipped, skipped_data, settings.MODEL_NAME,
    )

    return EnhancedMatchAnalysisResponse(
        matches=match_items,
        total_opportunities=total_opps,
        total_skipped=total_skipped,
        skipped_insufficient_data=skipped_data,
        model_name=settings.MODEL_NAME,
        xg_fallback_mode=settings.XG_FALLBACK_MODE,
    )


@router.get('/provider-status', response_model=ProviderStatusResponse)
def provider_status() -> ProviderStatusResponse:
    """Return the operational status of the configured odds providers."""
    settings = get_settings()
    svc = get_ingest_service()
    secondary_runtime = {source: item for source, item in svc._iter_secondary_providers()}

    secondary = [
        _build_provider_health(
            provider='the-odds-api.com',
            configured=bool(settings.THE_ODDS_API_KEY),
            requested_enabled=bool(settings.THE_ODDS_API_ENABLED),
            runtime=secondary_runtime.get('the-odds-api.com'),
        ),
        _build_provider_health(
            provider='oddspapi.com',
            configured=bool(settings.ODDSPAPI_KEY),
            requested_enabled=bool(settings.ODDSPAPI_ENABLED),
            runtime=secondary_runtime.get('oddspapi.com'),
        ),
    ]

    primary = _build_provider_health(
        provider='odds-api.io',
        configured=bool(settings.ODDS_API_IO_KEY),
        requested_enabled=True,
        runtime=svc._odds_provider,
    )
    return ProviderStatusResponse(
        **primary.model_dump(),
        secondary_providers=secondary,
    )
