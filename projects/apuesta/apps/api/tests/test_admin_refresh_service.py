from __future__ import annotations

from app.schemas import CompetitionCode, MarketKey, RefreshRequest, RefreshSummaryItem
from app.services.admin_refresh_service import build_refresh_health_summary


def test_build_refresh_health_summary_keeps_useful_refresh_as_succeeded() -> None:
    payload = RefreshRequest(
        competitions=[CompetitionCode.PD, CompetitionCode.CL],
        season=2025,
        markets=[MarketKey.OU_2_5],
        refresh_matches=True,
        refresh_xg=False,
        refresh_odds=True,
    )
    summary = build_refresh_health_summary(
        payload=payload,
        items=[
            RefreshSummaryItem(
                competition=CompetitionCode.PD,
                matches_upserted=4,
                odds_snapshots_inserted=10,
            ),
            RefreshSummaryItem(
                competition=CompetitionCode.CL,
                matches_upserted=0,
                odds_snapshots_inserted=2,
            ),
        ],
        warnings=[
            'provider=football-data.org code=payload_incomplete scope=matches competition=CL season=2025 missing_team_names=13',
            'provider=odds-api.io code=team_mapping_miss scope=events count=3 teams=Bodoe/Glimt,Galatasaray Istanbul',
        ],
        diagnostics_summary={
            'football_matches_missing_team_names': 13,
            'odds_team_mapping_not_found': 3,
            'odds_team_mapping_ambiguous': 0,
            'odds_events_in_scope': 5,
            'odds_events_matched': 4,
            'odds_snapshots_inserted': 12,
            'odds_rate_limited_runs': 0,
        },
    )

    assert summary.is_partial is False
    assert summary.critical_reasons == []
    assert summary.degraded_competitions == [CompetitionCode.CL]
    assert summary.odds_mapping_miss_count == 3
    assert summary.odds_snapshots_inserted_total == 12


def test_build_refresh_health_summary_marks_partial_when_mapping_blocks_all_odds() -> None:
    payload = RefreshRequest(
        competitions=[CompetitionCode.EPL],
        season=2025,
        markets=[MarketKey.OU_2_5],
        refresh_matches=True,
        refresh_xg=False,
        refresh_odds=True,
    )
    summary = build_refresh_health_summary(
        payload=payload,
        items=[
            RefreshSummaryItem(
                competition=CompetitionCode.EPL,
                matches_upserted=5,
                odds_snapshots_inserted=0,
            ),
        ],
        warnings=[
            'provider=odds-api.io code=team_mapping_miss scope=events count=4 teams=Bayer Leverkusen,Bayern Munich',
        ],
        diagnostics_summary={
            'football_matches_missing_team_names': 0,
            'odds_team_mapping_not_found': 4,
            'odds_team_mapping_ambiguous': 0,
            'odds_events_in_scope': 6,
            'odds_events_matched': 0,
            'odds_snapshots_inserted': 0,
            'odds_rate_limited_runs': 0,
        },
    )

    assert summary.is_partial is True
    assert summary.critical_reasons == ['mapping_coverage_low']


def test_build_refresh_health_summary_marks_partial_when_matches_payload_is_fully_degraded() -> None:
    payload = RefreshRequest(
        competitions=[CompetitionCode.CL],
        season=2025,
        markets=[MarketKey.OU_2_5],
        refresh_matches=True,
        refresh_xg=False,
        refresh_odds=False,
    )
    summary = build_refresh_health_summary(
        payload=payload,
        items=[
            RefreshSummaryItem(
                competition=CompetitionCode.CL,
                matches_upserted=0,
                odds_snapshots_inserted=0,
            ),
        ],
        warnings=[
            'provider=football-data.org code=payload_incomplete scope=matches competition=CL season=2025 missing_team_names=13',
        ],
        diagnostics_summary={
            'football_matches_missing_team_names': 13,
            'football_matches_missing_team_names_active_window': 4,
            'odds_team_mapping_not_found': 0,
            'odds_team_mapping_ambiguous': 0,
            'odds_events_in_scope': 0,
            'odds_events_matched': 0,
            'odds_snapshots_inserted': 0,
            'odds_rate_limited_runs': 0,
        },
    )

    assert summary.is_partial is True
    assert summary.critical_reasons == ['competition_payload_degraded']


def test_build_refresh_health_summary_keeps_provider_coverage_degradation_non_critical() -> None:
    payload = RefreshRequest(
        competitions=[CompetitionCode.EPL],
        season=2025,
        markets=[MarketKey.OU_2_5],
        refresh_matches=False,
        refresh_xg=False,
        refresh_odds=True,
    )
    summary = build_refresh_health_summary(
        payload=payload,
        items=[
            RefreshSummaryItem(
                competition=CompetitionCode.EPL,
                matches_upserted=0,
                odds_snapshots_inserted=0,
            ),
        ],
        warnings=[],
        diagnostics_summary={
            'odds_events_in_scope': 5,
            'odds_events_matched': 5,
            'odds_snapshots_inserted': 0,
            'odds_market_unavailable': 4,
            'odds_bookmaker_empty_payload': 6,
            'odds_provider_request_failures': 0,
            'odds_events_partial_insertion': 0,
            'odds_discard_match_link_missing': 0,
            'odds_team_mapping_not_found': 0,
            'odds_team_mapping_ambiguous': 0,
            'odds_rate_limited_runs': 0,
        },
    )

    assert summary.is_partial is False
    assert summary.critical_reasons == []
    assert summary.odds_market_unavailable_count == 4
    assert summary.odds_bookmaker_empty_payload_count == 6


def test_build_refresh_health_summary_ignores_inactive_placeholder_payload_gaps() -> None:
    payload = RefreshRequest(
        competitions=[CompetitionCode.CL],
        season=2025,
        markets=[MarketKey.OU_2_5],
        refresh_matches=True,
        refresh_xg=False,
        refresh_odds=False,
    )
    summary = build_refresh_health_summary(
        payload=payload,
        items=[
            RefreshSummaryItem(
                competition=CompetitionCode.CL,
                matches_upserted=6,
                odds_snapshots_inserted=0,
            ),
        ],
        warnings=[
            'provider=football-data.org code=payload_incomplete scope=matches competition=CL season=2025 missing_team_names=11 active_window_missing_team_names=0',
        ],
        diagnostics_summary={
            'football_matches_missing_team_names': 11,
            'football_matches_missing_team_names_active_window': 0,
            'odds_team_mapping_not_found': 0,
            'odds_team_mapping_ambiguous': 0,
            'odds_events_in_scope': 0,
            'odds_events_matched': 0,
            'odds_snapshots_inserted': 0,
            'odds_rate_limited_runs': 0,
        },
    )

    assert summary.is_partial is False
    assert summary.critical_reasons == []
