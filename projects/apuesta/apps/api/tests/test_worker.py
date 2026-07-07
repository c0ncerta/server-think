from __future__ import annotations

from app.core.settings import Settings
from app import worker as worker_module


class _FakeCoordinator:
    pass


class _FakeSchedulerController:
    pass


class _FakeWorker:
    instances: list['_FakeWorker'] = []

    def __init__(self, coordinator) -> None:
        self.coordinator = coordinator
        self.poll_calls = 0
        self.stop_calls = 0
        self.__class__.instances.append(self)

    def poll_once(self, *, timeout_seconds: int) -> None:
        self.poll_calls += 1
        raise KeyboardInterrupt

    def stop(self) -> None:
        self.stop_calls += 1


class _FakeSchedulerManager:
    instances: list['_FakeSchedulerManager'] = []

    def __init__(self, controller, settings) -> None:
        self.controller = controller
        self.settings = settings
        self.sync_calls = 0
        self.stop_calls = 0
        self.__class__.instances.append(self)

    def sync(self) -> None:
        self.sync_calls += 1

    def stop(self) -> None:
        self.stop_calls += 1


def _patch_worker_runtime(monkeypatch, settings: Settings, startup_calls: list[str]) -> None:
    _FakeWorker.instances.clear()
    _FakeSchedulerManager.instances.clear()

    monkeypatch.setattr(worker_module, 'get_settings', lambda: settings)
    monkeypatch.setattr(worker_module, 'RedisRefreshJobCoordinator', _FakeCoordinator)
    monkeypatch.setattr(worker_module, 'RedisSchedulerController', _FakeSchedulerController)
    monkeypatch.setattr(worker_module, 'get_refresh_job_coordinator', lambda: _FakeCoordinator())
    monkeypatch.setattr(worker_module, 'get_scheduler_controller', lambda: _FakeSchedulerController())
    monkeypatch.setattr(worker_module, 'RefreshWorker', _FakeWorker)
    monkeypatch.setattr(worker_module, 'WorkerSchedulerManager', _FakeSchedulerManager)
    monkeypatch.setattr(worker_module, '_startup_refresh', lambda: startup_calls.append('called'))
    monkeypatch.setattr(worker_module.time, 'sleep', lambda _: None)


def test_worker_skips_manual_startup_refresh_when_scheduler_is_enabled(monkeypatch) -> None:
    startup_calls: list[str] = []
    settings = Settings(AUTO_REFRESH_ON_START=True, SCHEDULER_ENABLED=True)
    _patch_worker_runtime(monkeypatch, settings, startup_calls)

    worker_module.main()

    assert startup_calls == []
    assert _FakeWorker.instances[0].poll_calls == 1
    assert _FakeWorker.instances[0].stop_calls == 1
    assert _FakeSchedulerManager.instances[0].sync_calls == 1
    assert _FakeSchedulerManager.instances[0].stop_calls == 1


def test_worker_runs_manual_startup_refresh_when_scheduler_is_disabled(monkeypatch) -> None:
    startup_calls: list[str] = []
    settings = Settings(AUTO_REFRESH_ON_START=True, SCHEDULER_ENABLED=False)
    _patch_worker_runtime(monkeypatch, settings, startup_calls)

    worker_module.main()

    assert startup_calls == ['called']
    assert _FakeWorker.instances[0].poll_calls == 1
    assert _FakeSchedulerManager.instances[0].sync_calls == 1
