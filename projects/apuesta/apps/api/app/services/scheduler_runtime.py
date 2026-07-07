from __future__ import annotations

import json
import logging
from functools import lru_cache
from datetime import datetime, timezone
from typing import Any

from app.core.scheduler import RefreshScheduler
from app.core.settings import Settings, get_settings

logger = logging.getLogger(__name__)


def _scheduler_status_key(settings: Settings) -> str:
    return f'{settings.SCHEDULER_CONTROL_PREFIX}:status'


def _scheduler_desired_key(settings: Settings) -> str:
    return f'{settings.SCHEDULER_CONTROL_PREFIX}:desired'


def build_scheduler_status(settings: Settings, *, running: bool = False) -> dict[str, Any]:
    now_utc = datetime.now(timezone.utc)
    competitions = settings.scheduler_competitions_list
    return {
        'running': running,
        'scope': {
            'competitions': competitions,
            'markets': settings.scheduler_markets_list,
            'season': settings.refresh_season(competitions=competitions, now_utc=now_utc),
            'auto_refresh_on_start': bool(settings.AUTO_REFRESH_ON_START),
        },
        'matches': {
            'interval_minutes': max(1, settings.SCHEDULER_INTERVAL_MINUTES),
            'last_run_at': None,
            'next_run_at': None,
            'last_error': None,
            'runs_completed': 0,
            'polling_tier': None,
            'backoff_active': False,
            'effective_interval_minutes': None,
            'last_selected_competitions': [],
            'last_event_budget': 0,
            'last_reason': None,
            'cycles_skipped_idle': 0,
            'cycles_skipped_fresh': 0,
            'cycles_backoff_active': 0,
            'last_events_deferred_budget': 0,
            'last_odds_snapshots_inserted_total': 0,
            'last_refresh_health_reasons': [],
        },
        'odds': {
            'interval_minutes': max(1, settings.SCHEDULER_ODDS_INTERVAL_MINUTES),
            'last_run_at': None,
            'next_run_at': None,
            'last_error': None,
            'runs_completed': 0,
            'polling_tier': 'warm' if settings.SMART_ODDS_POLLING_ENABLED else None,
            'backoff_active': False,
            'effective_interval_minutes': max(1, settings.SCHEDULER_ODDS_INTERVAL_MINUTES),
            'last_selected_competitions': [],
            'last_event_budget': 0,
            'last_reason': None,
            'cycles_skipped_idle': 0,
            'cycles_skipped_fresh': 0,
            'cycles_backoff_active': 0,
            'last_events_deferred_budget': 0,
            'last_odds_snapshots_inserted_total': 0,
            'last_refresh_health_reasons': [],
        },
    }


class MemorySchedulerController:
    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        self._scheduler = RefreshScheduler(self._settings)

    @property
    def status(self) -> dict[str, Any]:
        return self._scheduler.status

    def start(self) -> None:
        self._scheduler.start()

    def stop(self) -> None:
        self._scheduler.stop()

    def shutdown(self) -> None:
        self._scheduler.stop()


class RedisSchedulerController:
    def __init__(self, client, settings: Settings | None = None) -> None:
        self._client = client
        self._settings = settings or get_settings()

    @property
    def status(self) -> dict[str, Any]:
        raw = self._client.get(_scheduler_status_key(self._settings))
        if not raw:
            return build_scheduler_status(self._settings, running=False)
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            logger.warning('Ignoring invalid scheduler status payload from Redis.')
            return build_scheduler_status(self._settings, running=False)
        if not isinstance(payload, dict):
            return build_scheduler_status(self._settings, running=False)
        return payload

    def desired_running(self) -> bool:
        raw = self._client.get(_scheduler_desired_key(self._settings))
        if raw is None:
            return bool(self._settings.SCHEDULER_ENABLED)
        return str(raw).strip().lower() == 'running'

    def start(self) -> None:
        self._client.set(_scheduler_desired_key(self._settings), 'running')

    def stop(self) -> None:
        self._client.set(_scheduler_desired_key(self._settings), 'stopped')

    def publish_status(self, status: dict[str, Any]) -> None:
        self._client.set(_scheduler_status_key(self._settings), json.dumps(status))


class WorkerSchedulerManager:
    def __init__(self, controller: RedisSchedulerController, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        self._controller = controller
        self._scheduler = RefreshScheduler(self._settings, status_listener=self._controller.publish_status)
        self._controller.publish_status(self._scheduler.status)

    @property
    def status(self) -> dict[str, Any]:
        return self._scheduler.status

    def sync(self) -> None:
        desired_running = self._controller.desired_running()
        if desired_running and not self._scheduler.running:
            self._scheduler.start()
        elif not desired_running and self._scheduler.running:
            self._scheduler.stop()
        self._controller.publish_status(self._scheduler.status)

    def stop(self) -> None:
        self._scheduler.stop()
        self._controller.publish_status(self._scheduler.status)


@lru_cache(maxsize=1)
def get_memory_scheduler_controller() -> MemorySchedulerController:
    return MemorySchedulerController(get_settings())
