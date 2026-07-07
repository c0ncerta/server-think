from __future__ import annotations

from app.core.settings import Settings
from app.services.scheduler_runtime import RedisSchedulerController, build_scheduler_status


class _FakeRedis:
    def __init__(self) -> None:
        self._values: dict[str, str] = {}

    def get(self, key: str):
        return self._values.get(key)

    def set(self, key: str, value: str) -> bool:
        self._values[key] = value
        return True


def test_redis_scheduler_controller_publishes_and_reads_status() -> None:
    settings = Settings(SCHEDULER_CONTROL_PREFIX='apuesta:test-scheduler')
    client = _FakeRedis()
    controller = RedisSchedulerController(client, settings)
    status = build_scheduler_status(settings, running=True)
    status['matches']['runs_completed'] = 3
    status['matches']['next_run_at'] = '2026-03-18T12:05:00+00:00'

    controller.publish_status(status)

    assert controller.status['running'] is True
    assert controller.status['scope']['competitions'] == ['PD', 'EPL']
    assert controller.status['matches']['runs_completed'] == 3
    assert controller.status['matches']['next_run_at'] == '2026-03-18T12:05:00+00:00'
    assert controller.status['odds']['effective_interval_minutes'] == settings.SCHEDULER_ODDS_INTERVAL_MINUTES
    assert controller.status['odds']['backoff_active'] is False


def test_redis_scheduler_controller_tracks_desired_state() -> None:
    settings = Settings(SCHEDULER_CONTROL_PREFIX='apuesta:test-scheduler')
    client = _FakeRedis()
    controller = RedisSchedulerController(client, settings)

    assert controller.desired_running() is True

    controller.stop()
    assert controller.desired_running() is False

    controller.start()
    assert controller.desired_running() is True
    assert client.get('apuesta:test-scheduler:desired') == 'running'
