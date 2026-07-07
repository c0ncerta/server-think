from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.core.settings import Settings
from app.services.odds_polling_service import CompetitionPollingSnapshot, compute_odds_polling_decision


def test_odds_planner_skips_idle_cycles_without_upcoming_matches() -> None:
    settings = Settings()
    decision = compute_odds_polling_decision(
        competitions=['PD', 'EPL', 'CL'],
        markets=['OU_2_5'],
        snapshots=[
            CompetitionPollingSnapshot(competition='PD', tier_rank=0),
            CompetitionPollingSnapshot(competition='EPL', tier_rank=0),
            CompetitionPollingSnapshot(competition='CL', tier_rank=1),
        ],
        settings=settings,
    )

    assert decision.should_run is False
    assert decision.tier == 'idle'
    assert decision.reason == 'no_upcoming_matches'
    assert decision.competitions == []


def test_odds_planner_prioritizes_blocking_competitions_over_non_blocking_hot_matches() -> None:
    settings = Settings()
    decision = compute_odds_polling_decision(
        competitions=['PD', 'EPL', 'CL'],
        markets=['OU_2_5'],
        snapshots=[
            CompetitionPollingSnapshot(
                competition='PD',
                tier_rank=0,
                upcoming_matches=2,
                hot_matches=2,
                stale_matches=2,
                stale_hot_matches=2,
            ),
            CompetitionPollingSnapshot(
                competition='EPL',
                tier_rank=0,
                upcoming_matches=1,
                fresh_matches=1,
            ),
            CompetitionPollingSnapshot(
                competition='CL',
                tier_rank=1,
                upcoming_matches=2,
                hot_matches=2,
                stale_matches=2,
                stale_hot_matches=2,
            ),
        ],
        settings=settings,
    )

    assert decision.should_run is True
    assert decision.tier == 'hot'
    assert decision.reason == 'stale_blocking_hot'
    assert decision.competitions == ['PD']


def test_odds_planner_keeps_cl_only_cycles_at_warm_priority() -> None:
    settings = Settings()
    decision = compute_odds_polling_decision(
        competitions=['PD', 'EPL', 'CL'],
        markets=['OU_2_5'],
        snapshots=[
            CompetitionPollingSnapshot(competition='PD', tier_rank=0),
            CompetitionPollingSnapshot(competition='EPL', tier_rank=0),
            CompetitionPollingSnapshot(
                competition='CL',
                tier_rank=1,
                upcoming_matches=2,
                hot_matches=2,
                stale_matches=2,
                stale_hot_matches=2,
            ),
        ],
        settings=settings,
    )

    assert decision.should_run is True
    assert decision.tier == 'warm'
    assert decision.reason == 'stale_non_blocking_hot'
    assert decision.competitions == ['CL']


def test_odds_planner_skips_fresh_hot_blocking_competitions() -> None:
    now_utc = datetime(2026, 3, 19, 12, 0, tzinfo=timezone.utc)
    settings = Settings()
    decision = compute_odds_polling_decision(
        competitions=['PD', 'EPL'],
        markets=['OU_2_5'],
        snapshots=[
            CompetitionPollingSnapshot(
                competition='PD',
                tier_rank=0,
                upcoming_matches=2,
                hot_matches=2,
                fresh_matches=2,
                last_snapshot_at=now_utc - timedelta(minutes=10),
            ),
            CompetitionPollingSnapshot(
                competition='EPL',
                tier_rank=0,
                upcoming_matches=1,
                warm_matches=1,
                fresh_matches=1,
                last_snapshot_at=now_utc - timedelta(minutes=25),
            ),
        ],
        settings=settings,
        now_utc=now_utc,
    )

    assert decision.should_run is False
    assert decision.reason == 'odds_fresh'
    assert decision.tier == 'hot'


def test_odds_planner_enters_backoff_after_provider_throttle() -> None:
    now_utc = datetime(2026, 3, 19, 12, 0, tzinfo=timezone.utc)
    settings = Settings(SMART_ODDS_POLLING_BACKOFF_BASE_MINUTES=45)
    decision = compute_odds_polling_decision(
        competitions=['PD', 'EPL'],
        markets=['OU_2_5'],
        snapshots=[
            CompetitionPollingSnapshot(
                competition='PD',
                tier_rank=0,
                upcoming_matches=2,
                hot_matches=1,
                stale_matches=2,
                stale_hot_matches=1,
            ),
        ],
        settings=settings,
        now_utc=now_utc,
        backoff_until=now_utc + timedelta(minutes=30),
        provider_rate_limited=True,
    )

    assert decision.should_run is False
    assert decision.tier == 'backoff'
    assert decision.backoff_active is True
    assert decision.effective_interval_seconds >= 45 * 60
