from __future__ import annotations

from functools import lru_cache

from app.core.redis_client import get_redis_client
from app.core.settings import get_settings
from app.services.refresh_job_service import MemoryRefreshJobCoordinator, RedisRefreshJobCoordinator
from app.services.scheduler_runtime import MemorySchedulerController, RedisSchedulerController, get_memory_scheduler_controller


def resolve_refresh_job_backend() -> str:
    settings = get_settings()
    configured = settings.REFRESH_JOB_BACKEND
    if configured != 'auto':
        return configured
    return 'redis' if get_redis_client() is not None else 'memory'


@lru_cache(maxsize=1)
def get_refresh_job_coordinator():
    backend = resolve_refresh_job_backend()
    if backend == 'memory':
        return MemoryRefreshJobCoordinator()

    client = get_redis_client()
    if client is None:
        raise RuntimeError('REFRESH_JOB_BACKEND=redis requires REDIS_URL.')
    return RedisRefreshJobCoordinator(client, get_settings())


@lru_cache(maxsize=1)
def get_scheduler_controller():
    backend = resolve_refresh_job_backend()
    if backend == 'memory':
        return get_memory_scheduler_controller()

    client = get_redis_client()
    if client is None:
        raise RuntimeError('Redis-backed scheduler control requires REDIS_URL.')
    return RedisSchedulerController(client, get_settings())
