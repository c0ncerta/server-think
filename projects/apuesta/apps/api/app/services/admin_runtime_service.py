from __future__ import annotations

from fastapi import Request

from app.schemas import RefreshJobCreateResponse, RefreshRequest, SchedulerStatusResponse
from app.services.refresh_job_service import RefreshJobCoordinator, build_refresh_job_create_response
from app.services.runtime_registry import get_refresh_job_coordinator, get_scheduler_controller


class AdminRuntimeUnavailableError(RuntimeError):
    pass


def get_refresh_job_runner(request: Request) -> RefreshJobCoordinator:
    if hasattr(request.app.state, 'refresh_job_runner'):
        runner = getattr(request.app.state, 'refresh_job_runner', None)
        if runner is None:
            raise AdminRuntimeUnavailableError('Refresh job runner not initialised.')
        return runner
    try:
        return get_refresh_job_coordinator()
    except RuntimeError as exc:  # pragma: no cover - depends on runtime config.
        raise AdminRuntimeUnavailableError(str(exc)) from exc


def create_refresh_job(request: Request, payload: RefreshRequest) -> RefreshJobCreateResponse:
    runner = get_refresh_job_runner(request)
    return build_refresh_job_create_response(runner.enqueue(payload))


def get_scheduler(request: Request):
    if hasattr(request.app.state, 'scheduler'):
        scheduler = getattr(request.app.state, 'scheduler', None)
        if scheduler is None:
            raise AdminRuntimeUnavailableError('Scheduler not initialised.')
        return scheduler
    try:
        return get_scheduler_controller()
    except RuntimeError as exc:  # pragma: no cover - depends on runtime config.
        raise AdminRuntimeUnavailableError(str(exc)) from exc


def get_scheduler_status(request: Request) -> SchedulerStatusResponse:
    return SchedulerStatusResponse.model_validate(get_scheduler(request).status)


def start_scheduler(request: Request) -> SchedulerStatusResponse:
    scheduler = get_scheduler(request)
    scheduler.start()
    return SchedulerStatusResponse.model_validate(scheduler.status)


def stop_scheduler(request: Request) -> SchedulerStatusResponse:
    scheduler = get_scheduler(request)
    scheduler.stop()
    return SchedulerStatusResponse.model_validate(scheduler.status)
