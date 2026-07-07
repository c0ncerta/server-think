from __future__ import annotations

from datetime import datetime, timezone

from app.core.scheduler import RefreshScheduler
from app.core.settings import Settings


def test_settings_expose_separate_manual_and_scheduler_defaults() -> None:
    settings = Settings(
        DEFAULT_COMPETITIONS='PD,CL,EPL',
        DEFAULT_MARKETS='OU_2_5,MATCH_RESULT',
        SCHEDULER_DEFAULT_COMPETITIONS='PD,EPL',
        SCHEDULER_DEFAULT_MARKETS='OU_2_5',
    )

    assert settings.default_competitions_list == ['PD', 'CL', 'EPL']
    assert settings.scheduler_competitions_list == ['PD', 'EPL']
    assert settings.default_markets_list == ['OU_2_5', 'MATCH_RESULT']
    assert settings.scheduler_markets_list == ['OU_2_5']


def test_scheduler_defaults_fall_back_to_manual_defaults_when_empty() -> None:
    settings = Settings(
        DEFAULT_COMPETITIONS='PD,CL,EPL',
        DEFAULT_MARKETS='OU_2_5,MATCH_RESULT',
        SCHEDULER_DEFAULT_COMPETITIONS='',
        SCHEDULER_DEFAULT_MARKETS='',
    )

    assert settings.scheduler_competitions_list == ['PD', 'CL', 'EPL']
    assert settings.scheduler_markets_list == ['OU_2_5', 'MATCH_RESULT']


def test_refresh_scheduler_uses_scheduler_specific_scope() -> None:
    settings = Settings(
        DEFAULT_COMPETITIONS='PD,CL,EPL',
        DEFAULT_MARKETS='OU_2_5,MATCH_RESULT',
        SCHEDULER_DEFAULT_COMPETITIONS='PD,EPL',
        SCHEDULER_DEFAULT_MARKETS='OU_2_5',
        SCHEDULER_INTERVAL_MINUTES=360,
        SCHEDULER_ODDS_INTERVAL_MINUTES=30,
    )

    scheduler = RefreshScheduler(settings)

    assert scheduler._competitions == ['PD', 'EPL']
    assert scheduler._markets == ['OU_2_5']


def test_world_cup_scope_uses_current_year_for_refresh_season() -> None:
    settings = Settings(SCHEDULER_DEFAULT_COMPETITIONS='WC')

    assert settings.refresh_season(now_utc=datetime(2026, 6, 2, tzinfo=timezone.utc)) == 2026


def test_league_scope_keeps_european_season_in_first_half_of_year() -> None:
    settings = Settings(SCHEDULER_DEFAULT_COMPETITIONS='PD,EPL')

    assert settings.refresh_season(now_utc=datetime(2026, 6, 2, tzinfo=timezone.utc)) == 2025
