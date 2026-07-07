from __future__ import annotations

import time
from datetime import datetime
from threading import Event
from types import SimpleNamespace

import pytest

from app.core.scheduler import RefreshScheduler
from app.core.settings import Settings
from app.services.odds_polling_service import OddsPollingDecision


def _wait_until(predicate, *, timeout: float = 1.0, interval: float = 0.01) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(interval)
    raise AssertionError('Timed out waiting for scheduler condition')


def test_scheduler_runs_immediately_and_sets_next_run_at() -> None:
    published_statuses: list[dict[str, object]] = []
    scheduler = RefreshScheduler(Settings(), status_listener=published_statuses.append)
    scheduler._matches_interval = 0.2
    scheduler._odds_interval = 0.2

    matches_event = Event()
    odds_event = Event()
    started_at = time.monotonic()

    def run_matches() -> None:
        matches_event.set()

    def run_odds() -> None:
        odds_event.set()

    scheduler._refresh_matches_once = run_matches
    scheduler._refresh_odds_once = run_odds

    try:
        scheduler.start()

        assert matches_event.wait(1.0)
        assert odds_event.wait(1.0)

        assert time.monotonic() - started_at < 0.2

        _wait_until(
            lambda: scheduler.status['matches']['next_run_at'] is not None
            and scheduler.status['odds']['next_run_at'] is not None,
        )

        matches_status = scheduler.status['matches']
        odds_status = scheduler.status['odds']

        matches_delta = datetime.fromisoformat(matches_status['next_run_at']) - datetime.fromisoformat(matches_status['last_run_at'])
        odds_delta = datetime.fromisoformat(odds_status['next_run_at']) - datetime.fromisoformat(odds_status['last_run_at'])

        assert matches_status['runs_completed'] >= 1
        assert odds_status['runs_completed'] >= 1
        assert 0.15 <= matches_delta.total_seconds() <= 0.25
        assert 0.15 <= odds_delta.total_seconds() <= 0.25
        assert any(status['matches']['next_run_at'] is not None for status in published_statuses)
    finally:
        scheduler.stop()


def test_scheduler_retries_after_failure_and_keeps_next_run_at() -> None:
    scheduler = RefreshScheduler(Settings())
    scheduler._matches_interval = 0.05
    scheduler._odds_interval = 5.0

    attempts = {'matches': 0}
    second_success = Event()

    def flaky_matches() -> None:
        attempts['matches'] += 1
        if attempts['matches'] == 1:
            raise RuntimeError('boom')
        second_success.set()

    scheduler._refresh_matches_once = flaky_matches
    scheduler._refresh_odds_once = lambda: None

    try:
        scheduler.start()

        assert second_success.wait(1.0)
        _wait_until(lambda: scheduler.status['matches']['runs_completed'] == 1)

        matches_status = scheduler.status['matches']
        assert attempts['matches'] >= 2
        assert matches_status['last_error'] is None
        assert matches_status['next_run_at'] is not None
    finally:
        scheduler.stop()


def test_scheduler_stop_interrupts_sleep_without_waiting_for_interval() -> None:
    scheduler = RefreshScheduler(Settings())
    scheduler._matches_interval = 10.0
    scheduler._odds_interval = 10.0

    matches_event = Event()
    odds_event = Event()
    scheduler._refresh_matches_once = lambda: matches_event.set()
    scheduler._refresh_odds_once = lambda: odds_event.set()

    scheduler.start()
    try:
        assert matches_event.wait(1.0)
        assert odds_event.wait(1.0)

        stopped_at = time.monotonic()
        scheduler.stop()

        assert time.monotonic() - stopped_at < 0.5
        assert scheduler.running is False
    finally:
        if scheduler.running:
            scheduler.stop()


def test_odds_scheduler_skips_cycle_when_planner_returns_skip(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = Settings(SMART_ODDS_POLLING_ENABLED=True)
    scheduler = RefreshScheduler(settings)

    class _FakeSession:
        def __enter__(self):
            return object()

        def __exit__(self, exc_type, exc, tb) -> None:
            return None

    class _FakeProvider:
        rate_limited = False
        circuit_open = False

    fake_service = SimpleNamespace(_odds_provider=_FakeProvider())
    monkeypatch.setattr('app.database.SessionLocal', _FakeSession)
    monkeypatch.setattr('app.dependencies.get_ingest_service', lambda: fake_service)
    monkeypatch.setattr(
        'app.services.admin_refresh_service.run_admin_refresh',
        lambda **_kwargs: pytest.fail('run_admin_refresh should not be called on skipped cycles'),
    )
    monkeypatch.setattr('app.services.user_bet_settlement_service.settle_pending_user_bets', lambda _db: None)

    scheduler._odds_planner = SimpleNamespace(
        plan=lambda *args, **kwargs: OddsPollingDecision(
            should_run=False,
            tier='idle',
            reason='no_upcoming_matches',
            competitions=[],
            markets=['OU_2_5'],
            event_budget=0,
            effective_interval_seconds=900,
            events_deferred_budget=0,
            backoff_active=False,
        )
    )

    next_interval = scheduler._refresh_odds_once()

    assert next_interval == 900
    assert scheduler._odds.last_reason == 'no_upcoming_matches'
    assert scheduler._odds.polling_tier == 'idle'
    assert scheduler._odds.cycles_skipped_idle == 1


def test_odds_scheduler_passes_budget_and_priority_to_refresh(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = Settings(SMART_ODDS_POLLING_ENABLED=True)
    scheduler = RefreshScheduler(settings)
    captured: dict[str, object] = {}

    class _FakeSession:
        def __enter__(self):
            return object()

        def __exit__(self, exc_type, exc, tb) -> None:
            return None

    class _FakeProvider:
        rate_limited = False
        circuit_open = False

    fake_service = SimpleNamespace(_odds_provider=_FakeProvider())

    def _fake_run_admin_refresh(**kwargs):
        captured.update(kwargs)
        refresh_health = SimpleNamespace(
            odds_snapshots_inserted_total=11,
            critical_reasons=[],
            odds_rate_limited=False,
            odds_provider_request_failure_count=0,
            odds_market_unavailable_count=0,
            odds_bookmaker_empty_payload_count=0,
        )
        return SimpleNamespace(refresh_health=refresh_health)

    monkeypatch.setattr('app.database.SessionLocal', _FakeSession)
    monkeypatch.setattr('app.dependencies.get_ingest_service', lambda: fake_service)
    monkeypatch.setattr('app.services.admin_refresh_service.run_admin_refresh', _fake_run_admin_refresh)
    monkeypatch.setattr('app.services.user_bet_settlement_service.settle_pending_user_bets', lambda _db: None)

    scheduler._odds_planner = SimpleNamespace(
        plan=lambda *args, **kwargs: OddsPollingDecision(
            should_run=True,
            tier='hot',
            reason='stale_blocking_hot',
            competitions=['PD', 'EPL'],
            markets=['OU_2_5', 'BTTS'],
            event_budget=7,
            effective_interval_seconds=1200,
            competition_priority={'PD': 0, 'EPL': 1},
            events_deferred_budget=4,
            competitions_polled=2,
            backoff_active=False,
        )
    )

    next_interval = scheduler._refresh_odds_once()

    assert next_interval == 1200
    assert captured['odds_max_events_override'] == 7
    assert captured['odds_competition_priority'] == {'PD': 0, 'EPL': 1}
    assert captured['odds_polling_tier'] == 'hot'
    assert captured['odds_polling_reason'] == 'stale_blocking_hot'
    assert captured['odds_events_deferred_budget'] == 4
    assert scheduler._odds.last_event_budget == 7
    assert scheduler._odds.last_selected_competitions == ['PD', 'EPL']


def test_matches_scheduler_settles_user_bets_after_match_refresh(monkeypatch: pytest.MonkeyPatch) -> None:
    scheduler = RefreshScheduler(Settings())
    calls: dict[str, int] = {'refresh': 0, 'settle': 0}

    class _FakeSession:
        def __enter__(self):
            return object()

        def __exit__(self, exc_type, exc, tb) -> None:
            return None

    monkeypatch.setattr('app.database.SessionLocal', _FakeSession)
    monkeypatch.setattr('app.dependencies.get_ingest_service', lambda: object())

    def _fake_run_admin_refresh(**_kwargs):
        calls['refresh'] += 1
        return None

    def _fake_settle_pending_user_bets(_db):
        calls['settle'] += 1

    monkeypatch.setattr('app.services.admin_refresh_service.run_admin_refresh', _fake_run_admin_refresh)
    monkeypatch.setattr('app.services.user_bet_settlement_service.settle_pending_user_bets', _fake_settle_pending_user_bets)

    scheduler._refresh_matches_once()

    assert calls == {'refresh': 1, 'settle': 1}
