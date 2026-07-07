from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.services.admin_runtime_service import (
    AdminRuntimeUnavailableError,
    get_scheduler_status,
    start_scheduler,
    stop_scheduler,
)


def _request_with_scheduler(scheduler) -> SimpleNamespace:
    return SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(scheduler=scheduler)))


class _DummyScheduler:
    def __init__(self) -> None:
        self.start_called = 0
        self.stop_called = 0
        self.status = {
            'running': False,
            'scope': {
                'competitions': ['PD', 'EPL'],
                'markets': ['OU_2_5'],
                'season': 2025,
                'auto_refresh_on_start': True,
            },
            'matches': {
                'interval_minutes': 360,
                'last_run_at': None,
                'next_run_at': None,
                'last_error': None,
                'runs_completed': 0,
            },
            'odds': {
                'interval_minutes': 30,
                'last_run_at': None,
                'next_run_at': None,
                'last_error': None,
                'runs_completed': 0,
            },
        }

    def start(self) -> None:
        self.start_called += 1
        self.status['running'] = True

    def stop(self) -> None:
        self.stop_called += 1
        self.status['running'] = False


def test_scheduler_runtime_helpers_start_stop_and_report_status() -> None:
    scheduler = _DummyScheduler()
    request = _request_with_scheduler(scheduler)

    initial = get_scheduler_status(request)
    assert initial.running is False
    assert initial.scope.competitions == ['PD', 'EPL']
    assert initial.matches.interval_minutes == 360
    assert initial.odds.interval_minutes == 30

    started = start_scheduler(request)
    assert scheduler.start_called == 1
    assert started.running is True

    stopped = stop_scheduler(request)
    assert scheduler.stop_called == 1
    assert stopped.running is False


def test_scheduler_runtime_helpers_raise_when_scheduler_is_missing() -> None:
    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(scheduler=None)))

    with pytest.raises(AdminRuntimeUnavailableError, match='Scheduler not initialised.'):
        get_scheduler_status(request)
