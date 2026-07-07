from __future__ import annotations

import json
import logging
import socket
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Protocol

from fastapi import HTTPException
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.core.redis_client import RedisError
from app.core.settings import Settings, get_settings
from app.database import SessionLocal
from app.models import RefreshJob
from app.schemas import (
    AdminRefreshJobsDriftSummary,
    RefreshJobCreateResponse,
    RefreshJobResponse,
    RefreshJobStatus,
    RefreshRequest,
    RefreshResponse,
)
from app.services.admin_refresh_service import is_refresh_result_partial, run_admin_refresh

logger = logging.getLogger(__name__)

_ACTIVE_STATUSES = {RefreshJobStatus.queued.value, RefreshJobStatus.running.value}
_TERMINAL_STATUSES = {
    RefreshJobStatus.succeeded.value,
    RefreshJobStatus.partial.value,
    RefreshJobStatus.failed.value,
}


class RefreshJobConflictError(RuntimeError):
    def __init__(self, *, active_job_id: int, active_status: str) -> None:
        super().__init__(f'Another refresh job is active: #{active_job_id} ({active_status})')
        self.active_job_id = active_job_id
        self.active_status = active_status


class RefreshJobCoordinator(Protocol):
    def enqueue(self, payload: RefreshRequest) -> RefreshJob:
        raise NotImplementedError

    def recover_orphaned_jobs(self) -> int:
        raise NotImplementedError

    def stop(self) -> None:
        raise NotImplementedError


class MemoryRefreshJobCoordinator:
    """Local-only fallback that keeps refresh execution in-process."""

    def __init__(self) -> None:
        self._dispatch_lock = threading.Lock()
        self._refresh_lock = threading.Lock()
        self._threads: dict[int, threading.Thread] = {}

    def stop(self) -> None:
        threads = list(self._threads.values())
        for thread in threads:
            if thread.is_alive():
                thread.join(timeout=0.1)

    def recover_orphaned_jobs(self) -> int:
        recovered_at = datetime.now(timezone.utc)
        recovered_jobs = 0
        with self._dispatch_lock:
            with SessionLocal() as db:
                rows = list(
                    db.scalars(
                        select(RefreshJob)
                        .where(RefreshJob.status.in_(tuple(_ACTIVE_STATUSES)))
                        .order_by(RefreshJob.created_at.asc())
                    ).all()
                )
                for row in rows:
                    if _mark_job_orphaned(row, recovered_at=recovered_at):
                        recovered_jobs += 1
                if recovered_jobs > 0:
                    db.commit()
        return recovered_jobs

    def enqueue(self, payload: RefreshRequest) -> RefreshJob:
        payload_data = payload.model_dump(mode='json')
        with self._dispatch_lock:
            with SessionLocal() as db:
                active = db.scalar(
                    select(RefreshJob)
                    .where(RefreshJob.status.in_(tuple(_ACTIVE_STATUSES)))
                    .order_by(RefreshJob.created_at.desc())
                    .limit(1)
                )
                if active is not None:
                    raise RefreshJobConflictError(active_job_id=active.id, active_status=active.status)

                job = RefreshJob(
                    status=RefreshJobStatus.queued.value,
                    request_payload=payload_data,
                )
                db.add(job)
                db.commit()
                db.refresh(job)
                job_id = job.id

            thread = threading.Thread(
                target=self._run_job,
                args=(job_id,),
                daemon=True,
                name=f'refresh-job-{job_id}',
            )
            self._threads[job_id] = thread
            thread.start()
            logger.info('refresh job enqueued id=%s backend=memory', job_id)
            return job

    def _run_job(self, job_id: int) -> None:
        from app.dependencies import get_ingest_service

        ingest_service = get_ingest_service()
        with self._refresh_lock:
            self._mark_running(job_id)
            try:
                with SessionLocal() as db:
                    job = db.get(RefreshJob, job_id)
                    if job is None:
                        return
                    payload = RefreshRequest.model_validate(job.request_payload or {})
                    result = run_admin_refresh(
                        payload=payload,
                        db=db,
                        ingest_service=ingest_service,
                    )
                    final_status = (
                        RefreshJobStatus.partial.value
                        if is_refresh_result_partial(result)
                        else RefreshJobStatus.succeeded.value
                    )
                    _finish_job(
                        db,
                        job=job,
                        final_status=final_status,
                        result=result,
                    )
                    logger.info('refresh job completed id=%s status=%s backend=memory', job_id, final_status)
            except HTTPException as exc:
                self._mark_failed(job_id, _http_error_to_message(exc))
            except Exception as exc:  # pragma: no cover
                self._mark_failed(job_id, f'{exc.__class__.__name__}: {exc}')
            finally:
                self._threads.pop(job_id, None)

    def _mark_running(self, job_id: int) -> None:
        with SessionLocal() as db:
            job = db.get(RefreshJob, job_id)
            if job is None:
                return
            now_utc = datetime.now(timezone.utc)
            job.status = RefreshJobStatus.running.value
            if job.started_at is None:
                job.started_at = now_utc
            job.heartbeat_at = now_utc
            job.worker_id = _default_worker_id(prefix='memory')
            db.commit()

    def _mark_failed(self, job_id: int, message: str) -> None:
        with SessionLocal() as db:
            job = db.get(RefreshJob, job_id)
            if job is None:
                return
            _fail_job(db, job=job, message=message)
        logger.warning('refresh job failed id=%s backend=memory error=%s', job_id, message)


class RedisRefreshJobCoordinator:
    def __init__(self, client, settings: Settings | None = None) -> None:
        self._client = client
        self._settings = settings or get_settings()

    @property
    def settings(self) -> Settings:
        return self._settings

    def stop(self) -> None:
        return None

    def queue_key(self) -> str:
        return self._settings.REFRESH_JOB_QUEUE_KEY

    def event_channel(self, job_id: int) -> str:
        return f'{self._settings.REFRESH_JOB_EVENT_PREFIX}:{job_id}'

    def enqueue(self, payload: RefreshRequest) -> RefreshJob:
        token = self._acquire_lock(
            self._settings.REFRESH_JOB_DISPATCH_LOCK_KEY,
            ttl_seconds=max(5, self._settings.REFRESH_JOB_HEARTBEAT_SECONDS * 2),
        )
        if token is None:
            raise RuntimeError('Refresh dispatch lock unavailable.')

        try:
            with SessionLocal() as db:
                active = db.scalar(
                    select(RefreshJob)
                    .where(RefreshJob.status.in_(tuple(_ACTIVE_STATUSES)))
                    .order_by(RefreshJob.created_at.desc())
                    .limit(1)
                )
                if active is not None:
                    raise RefreshJobConflictError(active_job_id=active.id, active_status=active.status)

                job = RefreshJob(
                    status=RefreshJobStatus.queued.value,
                    request_payload=payload.model_dump(mode='json'),
                )
                db.add(job)
                db.commit()
                db.refresh(job)

                job_id = job.id

            self._client.rpush(self.queue_key(), str(job_id))
            with SessionLocal() as db:
                row = db.get(RefreshJob, job_id)
                if row is not None:
                    self.publish_job_event('queued', row)
                    return row
            raise RuntimeError(f'Refresh job #{job_id} disappeared after enqueue.')
        finally:
            self._release_lock(self._settings.REFRESH_JOB_DISPATCH_LOCK_KEY, token)

    def dequeue(self, *, timeout_seconds: int = 1) -> int | None:
        try:
            item = self._client.blpop(self.queue_key(), timeout=max(1, timeout_seconds))
        except RedisError as exc:
            logger.warning('refresh job dequeue failed temporarily: %s', exc)
            return None
        if item is None:
            return None
        _queue, raw_job_id = item
        try:
            return int(raw_job_id)
        except (TypeError, ValueError):
            logger.warning('Ignoring invalid refresh queue payload=%s', raw_job_id)
            return None

    def recover_orphaned_jobs(self) -> int:
        recovered_at = datetime.now(timezone.utc)
        stale_before = recovered_at - timedelta(
            seconds=self._settings.REFRESH_JOB_LOCK_TTL_SECONDS + self._settings.REFRESH_JOB_RECOVERY_GRACE_SECONDS,
        )
        recovered_jobs = 0

        with SessionLocal() as db:
            rows = list(
                db.scalars(
                    select(RefreshJob)
                    .where(RefreshJob.status.in_(tuple(_ACTIVE_STATUSES)))
                    .order_by(RefreshJob.created_at.asc())
                ).all()
            )
            for row in rows:
                if not _is_job_stale(row, stale_before=stale_before):
                    continue
                if _mark_job_orphaned(row, recovered_at=recovered_at):
                    recovered_jobs += 1
                    self.publish_job_event('failed', row)
            if recovered_jobs > 0:
                db.commit()

        return recovered_jobs

    def publish_job_event(self, event_name: str, row: RefreshJob) -> None:
        payload = map_refresh_job_response(row).model_dump(mode='json')
        try:
            self._client.publish(
                self.event_channel(row.id),
                json.dumps({'event': event_name, 'job': payload}),
            )
        except RedisError as exc:
            logger.warning(
                'refresh job event publish failed temporarily job=%s event=%s error=%s',
                row.id,
                event_name,
                exc,
            )

    def acquire_run_lock(self) -> str | None:
        return self._acquire_lock(
            self._settings.REFRESH_JOB_RUN_LOCK_KEY,
            ttl_seconds=self._settings.REFRESH_JOB_LOCK_TTL_SECONDS,
        )

    def refresh_run_lock(self, token: str) -> bool:
        return self._refresh_lock(
            self._settings.REFRESH_JOB_RUN_LOCK_KEY,
            token=token,
            ttl_seconds=self._settings.REFRESH_JOB_LOCK_TTL_SECONDS,
        )

    def release_run_lock(self, token: str) -> bool:
        return self._release_lock(self._settings.REFRESH_JOB_RUN_LOCK_KEY, token)

    def _acquire_lock(self, key: str, *, ttl_seconds: int) -> str | None:
        token = str(uuid.uuid4())
        ok = self._client.set(key, token, nx=True, ex=max(1, ttl_seconds))
        return token if ok else None

    def _refresh_lock(self, key: str, *, token: str, ttl_seconds: int) -> bool:
        script = """
if redis.call('GET', KEYS[1]) == ARGV[1] then
  return redis.call('EXPIRE', KEYS[1], ARGV[2])
end
return 0
"""
        try:
            result = self._client.eval(script, 1, key, token, max(1, ttl_seconds))
        except RedisError:
            return False
        return bool(result)

    def _release_lock(self, key: str, token: str | None) -> bool:
        if token is None:
            return False
        script = """
if redis.call('GET', KEYS[1]) == ARGV[1] then
  return redis.call('DEL', KEYS[1])
end
return 0
"""
        try:
            result = self._client.eval(script, 1, key, token)
        except RedisError:
            return False
        return bool(result)


class RefreshWorker:
    def __init__(self, coordinator: RedisRefreshJobCoordinator, *, worker_id: str | None = None) -> None:
        self._coordinator = coordinator
        self._settings = coordinator.settings
        self._worker_id = worker_id or _default_worker_id(prefix='worker')
        self._stop_event = threading.Event()

    def stop(self) -> None:
        self._stop_event.set()

    def run_forever(self) -> None:
        recovered = self._coordinator.recover_orphaned_jobs()
        if recovered > 0:
            logger.warning('Recovered %s stale refresh jobs before worker loop startup.', recovered)

        while not self._stop_event.is_set():
            self.poll_once(timeout_seconds=1)

    def poll_once(self, *, timeout_seconds: int = 1) -> bool:
        job_id = self._coordinator.dequeue(timeout_seconds=timeout_seconds)
        if job_id is None:
            return False
        self._run_job(job_id)
        return True

    def _run_job(self, job_id: int) -> None:
        lock_token = self._coordinator.acquire_run_lock()
        if lock_token is None:
            logger.info('refresh worker skipped job=%s because another worker holds the run lock', job_id)
            return

        heartbeat_stop = threading.Event()
        lease_lost = threading.Event()
        heartbeat_thread = threading.Thread(
            target=self._heartbeat_loop,
            args=(job_id, lock_token, heartbeat_stop, lease_lost),
            daemon=True,
            name=f'refresh-heartbeat-{job_id}',
        )

        try:
            with SessionLocal() as db:
                job = db.get(RefreshJob, job_id)
                if job is None or job.status in _TERMINAL_STATUSES:
                    return
                _mark_running(db, job=job, worker_id=self._worker_id)
                self._coordinator.publish_job_event('running', job)

            heartbeat_thread.start()

            from app.dependencies import get_ingest_service

            ingest_service = get_ingest_service()
            with SessionLocal() as db:
                job = db.get(RefreshJob, job_id)
                if job is None:
                    return
                payload = RefreshRequest.model_validate(job.request_payload or {})
                result = run_admin_refresh(
                    payload=payload,
                    db=db,
                    ingest_service=ingest_service,
                )
                if lease_lost.is_set():
                    _fail_job(
                        db,
                        job=job,
                        message='Refresh worker lease expired before completion.',
                    )
                    self._coordinator.publish_job_event('failed', job)
                    return

                final_status = (
                    RefreshJobStatus.partial.value
                    if is_refresh_result_partial(result)
                    else RefreshJobStatus.succeeded.value
                )
                _finish_job(
                    db,
                    job=job,
                    final_status=final_status,
                    result=result,
                    worker_id=self._worker_id,
                )
                self._coordinator.publish_job_event(final_status, job)
                logger.info('refresh job completed id=%s status=%s backend=redis', job_id, final_status)
        except HTTPException as exc:
            self._mark_failed(job_id, _http_error_to_message(exc))
        except Exception as exc:  # pragma: no cover
            self._mark_failed(job_id, f'{exc.__class__.__name__}: {exc}')
        finally:
            heartbeat_stop.set()
            if heartbeat_thread.is_alive():
                heartbeat_thread.join(timeout=0.5)
            released = self._coordinator.release_run_lock(lock_token)
            if not released and not lease_lost.is_set():
                logger.warning('refresh worker could not release run lock for job=%s', job_id)

    def _heartbeat_loop(
        self,
        job_id: int,
        lock_token: str,
        stop_event: threading.Event,
        lease_lost: threading.Event,
    ) -> None:
        interval = max(1.0, float(self._settings.REFRESH_JOB_HEARTBEAT_SECONDS))
        while not stop_event.wait(interval):
            if not self._coordinator.refresh_run_lock(lock_token):
                lease_lost.set()
                return

            with SessionLocal() as db:
                job = db.get(RefreshJob, job_id)
                if job is None or job.status in _TERMINAL_STATUSES:
                    return
                job.heartbeat_at = datetime.now(timezone.utc)
                job.worker_id = self._worker_id
                db.commit()

    def _mark_failed(self, job_id: int, message: str) -> None:
        with SessionLocal() as db:
            job = db.get(RefreshJob, job_id)
            if job is None:
                return
            _fail_job(db, job=job, message=message, worker_id=self._worker_id)
            self._coordinator.publish_job_event('failed', job)
        logger.warning('refresh job failed id=%s backend=redis error=%s', job_id, message)


def map_refresh_job_response(row: RefreshJob) -> RefreshJobResponse:
    payload = row.request_payload if isinstance(row.request_payload, dict) else {}
    response_payload = row.response_payload if isinstance(row.response_payload, dict) else None
    return RefreshJobResponse(
        job_id=row.id,
        status=RefreshJobStatus(row.status),
        created_at=row.created_at,
        started_at=row.started_at,
        finished_at=row.finished_at,
        request=RefreshRequest.model_validate(payload),
        result=RefreshResponse.model_validate(response_payload) if response_payload else None,
        error=row.error_message,
    )


def build_refresh_job_create_response(row: RefreshJob) -> RefreshJobCreateResponse:
    return RefreshJobCreateResponse(
        job_id=row.id,
        status=RefreshJobStatus(row.status),
        created_at=row.created_at,
    )


def get_refresh_job_response(db: Session, *, job_id: int) -> RefreshJobResponse | None:
    row = db.get(RefreshJob, job_id)
    if row is None:
        return None
    return map_refresh_job_response(row)


def summarize_refresh_jobs_window(
    db: Session,
    *,
    window_hours: int,
    now_utc: datetime,
) -> AdminRefreshJobsDriftSummary:
    window_start = now_utc - timedelta(hours=window_hours)
    totals = db.execute(
        select(
            func.count().label('total_jobs'),
            func.sum(case((RefreshJob.status == RefreshJobStatus.partial.value, 1), else_=0)).label('partial_jobs'),
            func.sum(case((RefreshJob.status == RefreshJobStatus.failed.value, 1), else_=0)).label('failed_jobs'),
        )
        .select_from(RefreshJob)
        .where(RefreshJob.created_at >= window_start)
    ).one()

    total_jobs = int(totals.total_jobs or 0)
    partial_jobs = int(totals.partial_jobs or 0)
    failed_jobs = int(totals.failed_jobs or 0)
    return AdminRefreshJobsDriftSummary(
        window_hours=window_hours,
        total_jobs=total_jobs,
        partial_jobs=partial_jobs,
        failed_jobs=failed_jobs,
        partial_ratio=(partial_jobs / total_jobs) if total_jobs > 0 else 0.0,
        failed_ratio=(failed_jobs / total_jobs) if total_jobs > 0 else 0.0,
    )


def _http_error_to_message(exc: HTTPException) -> str:
    detail = exc.detail
    if isinstance(detail, str):
        return detail
    if detail is None:
        return f'HTTPException {exc.status_code}'
    return str(detail)


def _mark_running(db: Session, *, job: RefreshJob, worker_id: str) -> None:
    now_utc = datetime.now(timezone.utc)
    job.status = RefreshJobStatus.running.value
    if job.started_at is None:
        job.started_at = now_utc
    job.finished_at = None
    job.error_message = None
    job.heartbeat_at = now_utc
    job.worker_id = worker_id
    db.commit()


def _finish_job(
    db: Session,
    *,
    job: RefreshJob,
    final_status: str,
    result: RefreshResponse,
    worker_id: str | None = None,
) -> None:
    job.status = final_status
    job.response_payload = result.model_dump(mode='json')
    job.error_message = None
    job.finished_at = datetime.now(timezone.utc)
    job.heartbeat_at = job.finished_at
    if worker_id:
        job.worker_id = worker_id
    db.commit()


def _fail_job(
    db: Session,
    *,
    job: RefreshJob,
    message: str,
    worker_id: str | None = None,
) -> None:
    job.status = RefreshJobStatus.failed.value
    job.error_message = message
    job.finished_at = datetime.now(timezone.utc)
    job.heartbeat_at = job.finished_at
    if worker_id:
        job.worker_id = worker_id
    db.commit()


def _is_job_stale(job: RefreshJob, *, stale_before: datetime) -> bool:
    if job.status == RefreshJobStatus.running.value:
        last_seen = job.heartbeat_at or job.started_at or job.created_at
        return bool(last_seen and last_seen <= stale_before)
    if job.status == RefreshJobStatus.queued.value:
        created_at = job.created_at or datetime.now(timezone.utc)
        return created_at <= stale_before
    return False


def _mark_job_orphaned(job: RefreshJob, *, recovered_at: datetime) -> bool:
    if job.status not in _ACTIVE_STATUSES:
        return False

    original_status = job.status
    original_started_at = job.started_at

    if job.started_at is None:
        job.started_at = job.created_at or recovered_at
    job.status = RefreshJobStatus.failed.value
    job.finished_at = recovered_at
    job.heartbeat_at = recovered_at

    recovery_message = _build_orphan_recovery_message(
        original_status=original_status,
        started_at=original_started_at,
        recovered_at=recovered_at,
    )
    if job.error_message:
        if recovery_message not in job.error_message:
            job.error_message = f'{job.error_message} | {recovery_message}'
    else:
        job.error_message = recovery_message

    return True


def _build_orphan_recovery_message(
    *,
    original_status: str,
    started_at: datetime | None,
    recovered_at: datetime,
) -> str:
    if started_at is None:
        return f'recovered_orphaned_refresh_job status={original_status}'
    runtime_seconds = max(0, int((recovered_at - started_at).total_seconds()))
    return (
        f'recovered_orphaned_refresh_job status={original_status} '
        f'runtime_seconds={runtime_seconds}'
    )


def _default_worker_id(*, prefix: str) -> str:
    hostname = socket.gethostname().strip() or 'unknown-host'
    return f'{prefix}:{hostname}:{uuid.uuid4().hex[:8]}'
