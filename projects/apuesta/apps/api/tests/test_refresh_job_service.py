from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.models import RefreshJob
from app.schemas import RefreshRequest
from app.schemas import RefreshJobStatus
from app.services.refresh_job_service import RedisRefreshJobCoordinator, _is_job_stale, _mark_job_orphaned


class _RedisTimeout(Exception):
    pass


class _BlockingRedisClient:
    def blpop(self, *_args, **_kwargs):
        raise _RedisTimeout('Timeout reading from socket')


class _EventRedisClient:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    def publish(self, channel: str, payload: str) -> None:
        self.calls.append((channel, payload))
        raise _RedisTimeout('Timeout reading from socket')


def test_mark_job_orphaned_from_queued_sets_failed_and_timestamps() -> None:
    created_at = datetime(2026, 3, 11, 9, 0, tzinfo=timezone.utc)
    recovered_at = created_at + timedelta(minutes=5)
    row = RefreshJob(
        id=10,
        status=RefreshJobStatus.queued.value,
        request_payload={},
        created_at=created_at,
        started_at=None,
        finished_at=None,
        error_message=None,
    )

    changed = _mark_job_orphaned(row, recovered_at=recovered_at)

    assert changed is True
    assert row.status == RefreshJobStatus.failed.value
    assert row.started_at == created_at
    assert row.finished_at == recovered_at
    assert row.error_message == 'recovered_orphaned_refresh_job status=queued'


def test_mark_job_orphaned_from_running_keeps_existing_error_and_adds_runtime() -> None:
    created_at = datetime(2026, 3, 11, 9, 0, tzinfo=timezone.utc)
    started_at = created_at + timedelta(seconds=30)
    recovered_at = started_at + timedelta(seconds=90)
    row = RefreshJob(
        id=11,
        status=RefreshJobStatus.running.value,
        request_payload={},
        created_at=created_at,
        started_at=started_at,
        finished_at=None,
        error_message='previous_failure_hint',
    )

    changed = _mark_job_orphaned(row, recovered_at=recovered_at)

    assert changed is True
    assert row.status == RefreshJobStatus.failed.value
    assert row.started_at == started_at
    assert row.finished_at == recovered_at
    assert row.error_message == (
        'previous_failure_hint | '
        'recovered_orphaned_refresh_job status=running runtime_seconds=90'
    )


def test_mark_job_orphaned_ignores_terminal_statuses() -> None:
    created_at = datetime(2026, 3, 11, 9, 0, tzinfo=timezone.utc)
    recovered_at = created_at + timedelta(minutes=1)
    row = RefreshJob(
        id=12,
        status=RefreshJobStatus.succeeded.value,
        request_payload={},
        created_at=created_at,
        started_at=created_at,
        finished_at=created_at,
        error_message=None,
    )

    changed = _mark_job_orphaned(row, recovered_at=recovered_at)

    assert changed is False
    assert row.status == RefreshJobStatus.succeeded.value
    assert row.finished_at == created_at
    assert row.error_message is None


def test_is_job_stale_uses_heartbeat_for_running_jobs() -> None:
    now_utc = datetime(2026, 3, 16, 12, 0, tzinfo=timezone.utc)
    stale_before = now_utc - timedelta(minutes=5)
    row = RefreshJob(
        id=20,
        status=RefreshJobStatus.running.value,
        request_payload={},
        created_at=now_utc - timedelta(minutes=30),
        started_at=now_utc - timedelta(minutes=20),
        heartbeat_at=now_utc - timedelta(minutes=6),
    )

    assert _is_job_stale(row, stale_before=stale_before) is True


def test_is_job_stale_keeps_recently_queued_jobs_active() -> None:
    now_utc = datetime(2026, 3, 16, 12, 0, tzinfo=timezone.utc)
    stale_before = now_utc - timedelta(minutes=5)
    row = RefreshJob(
        id=21,
        status=RefreshJobStatus.queued.value,
        request_payload={},
        created_at=now_utc - timedelta(minutes=2),
    )

    assert _is_job_stale(row, stale_before=stale_before) is False


def test_redis_dequeue_treats_transient_redis_errors_as_empty_queue(monkeypatch) -> None:
    from app.services import refresh_job_service as module

    monkeypatch.setattr(module, 'RedisError', _RedisTimeout)
    coordinator = RedisRefreshJobCoordinator(_BlockingRedisClient())

    assert coordinator.dequeue(timeout_seconds=1) is None


def test_publish_job_event_swallow_transient_redis_errors(monkeypatch) -> None:
    from app.services import refresh_job_service as module

    monkeypatch.setattr(module, 'RedisError', _RedisTimeout)
    coordinator = RedisRefreshJobCoordinator(_EventRedisClient())
    row = RefreshJob(
        id=30,
        status=RefreshJobStatus.queued.value,
        request_payload=RefreshRequest(
            competitions=['PD'],
            season=2025,
            markets=['OU_1_5'],
            refresh_matches=True,
            refresh_odds=False,
            refresh_xg=False,
        ).model_dump(mode='json'),
        created_at=datetime(2026, 3, 16, 12, 0, tzinfo=timezone.utc),
    )

    coordinator.publish_job_event('queued', row)
