from copy import deepcopy
from pathlib import Path

from sqlalchemy.orm import Session

from app.adapters.moneyprinter_adapter import (
    RenderExecutionError,
    render_job_with_moneyprinter,
)
from app.config import settings
from app.db import SessionLocal
from app.models import Job, utcnow
from app.services.job_service import (
    append_job_logs,
    build_retry_payload,
    get_job_for_tenant,
    increment_job_attempt,
    mark_job_completed,
    mark_job_failed,
    mark_job_processing,
    serialize_datetime,
    set_job_logs,
    set_job_phase,
    set_webhook_status,
)
from app.services.storage_service import (
    cleanup_job_workspace,
    ensure_job_paths,
    reset_job_runtime_paths,
)
from app.services.webhook_service import send_job_webhook


def _get_job(db: Session, job_id: str) -> Job | None:
    return db.get(Job, job_id)


def _build_attempt_log(attempt_number: int, payload: dict, *, outcome: str, details: dict) -> dict:
    return {
        "attempt": attempt_number,
        "outcome": outcome,
        "tts_provider": details.get("tts_provider") or ("elevenlabs" if payload.get("elevenlabs_api_key") else "tiktok"),
        "subtitle_style": payload.get("subtitle_style", "classic"),
        "stock_provider": payload.get("stock_provider", "pexels"),
        "min_duration_seconds": payload.get("min_duration_seconds"),
        **details,
    }


def _dispatch_terminal_webhook(job_id: str) -> None:
    with SessionLocal() as db:
        job = _get_job(db, job_id)
        if job is None:
            return
        if not job.webhook_url:
            set_webhook_status(db, job, "disabled")
            return
        set_job_phase(db, job, "uploading_webhook")
        set_webhook_status(db, job, "delivering")
        job = _get_job(db, job_id)
        if job is None:
            return
        webhook_result = send_job_webhook(job)
        append_job_logs(
            db,
            job,
            "webhook_attempts",
            {
                "status": webhook_result.status,
                "attempts": webhook_result.attempts,
            },
        )
        set_webhook_status(db, job, webhook_result.status)
        set_job_phase(db, job, "finished" if job.status == "completed" else "error")


def process_video_job(job_id: str) -> dict:
    with SessionLocal() as db:
        job = _get_job(db, job_id)
        if job is None:
            return {"ok": False, "error": "Job not found."}

        mark_job_processing(db, job, phase="preparing")
        tenant_id = job.tenant_id
        payload = deepcopy(job.payload_json or {})
        min_duration_seconds = int(job.min_duration_seconds or settings.default_min_duration_seconds)
        base_logs = deepcopy(job.logs or {})

    job_paths = ensure_job_paths(tenant_id=tenant_id, job_id=job_id)
    max_attempts = max(1, settings.max_render_attempts)

    last_error_message = "Unknown render failure."
    for attempt in range(1, max_attempts + 1):
        reset_job_runtime_paths(job_paths)
        with SessionLocal() as db:
            job = _get_job(db, job_id)
            if job is None:
                return {"ok": False, "error": "Job vanished before processing."}
            increment_job_attempt(db, job)
            mark_job_processing(db, job, phase="rendering")

        attempt_payload = deepcopy(payload)
        attempt_payload["min_duration_seconds"] = min_duration_seconds

        try:
            result = render_job_with_moneyprinter(
                job_id=job_id,
                tenant_id=tenant_id,
                payload=attempt_payload,
                job_paths=job_paths,
            )
            duration_seconds = result.audio_duration_seconds or result.duration_seconds or 0.0
            file_size_bytes = None
            output_path = Path(result.output_path).expanduser().resolve()
            if output_path.exists():
                file_size_bytes = output_path.stat().st_size
            attempt_log = _build_attempt_log(
                attempt_number=attempt,
                payload=attempt_payload,
                outcome="completed",
                details={
                    "stdout": result.stdout,
                    "stderr": result.stderr,
                    "duration_seconds": duration_seconds,
                    "audio_duration_seconds": result.audio_duration_seconds,
                    "video_duration_seconds": result.duration_seconds,
                    "output_path": result.output_path,
                    "file_size_bytes": file_size_bytes,
                    "tts_provider": result.tts_provider,
                    "render_provider": result.render_provider,
                    "runner_result": result.raw_result,
                    "completed_at": serialize_datetime(utcnow()),
                },
            )

            with SessionLocal() as db:
                job = _get_job(db, job_id)
                if job is None:
                    return {"ok": False, "error": "Job vanished after render."}
                append_job_logs(db, job, "attempts", attempt_log)

            if duration_seconds >= float(min_duration_seconds):
                with SessionLocal() as db:
                    job = _get_job(db, job_id)
                    if job is not None:
                        mark_job_completed(db, job, result.output_path)
                cleanup_job_workspace(
                    job_paths=job_paths,
                    keep_output=True,
                    keep_runner_files=settings.keep_success_artifacts,
                )
                _dispatch_terminal_webhook(job_id)
                return {"ok": True, "output_path": result.output_path}

            if attempt < max_attempts:
                payload = build_retry_payload(payload, attempt, min_duration_seconds)
                with SessionLocal() as db:
                    job = _get_job(db, job_id)
                    if job is not None:
                        append_job_logs(
                            db,
                            job,
                            "duration_retries",
                            {
                                "attempt": attempt,
                                "observed_duration_seconds": duration_seconds,
                                "required_duration_seconds": min_duration_seconds,
                            },
                        )
                continue

            last_error_message = (
                f"Rendered video duration {duration_seconds:.2f}s is below required "
                f"minimum of {min_duration_seconds}s."
            )
        except RenderExecutionError as exc:
            last_error_message = str(exc)
            with SessionLocal() as db:
                job = _get_job(db, job_id)
                if job is not None:
                    append_job_logs(
                        db,
                        job,
                        "attempts",
                        _build_attempt_log(
                            attempt_number=attempt,
                            payload=attempt_payload,
                            outcome="failed",
                            details={
                                "stdout": exc.stdout,
                                "stderr": exc.stderr,
                                "runner_result": exc.raw_result,
                                "error": str(exc),
                            },
                        ),
                    )
            if attempt < max_attempts:
                payload = build_retry_payload(payload, attempt, min_duration_seconds)
                continue
        except Exception as exc:
            last_error_message = str(exc)
            with SessionLocal() as db:
                job = _get_job(db, job_id)
                if job is not None:
                    append_job_logs(
                        db,
                        job,
                        "attempts",
                        _build_attempt_log(
                            attempt_number=attempt,
                            payload=attempt_payload,
                            outcome="failed",
                            details={"error": str(exc)},
                        ),
                    )
            if attempt < max_attempts:
                payload = build_retry_payload(payload, attempt, min_duration_seconds)
                continue

        break

    with SessionLocal() as db:
        job = _get_job(db, job_id)
        if job is not None:
            if not job.logs and base_logs:
                set_job_logs(db, job, base_logs)
            mark_job_failed(db, job, last_error_message)

    if not settings.keep_failed_artifacts:
        cleanup_job_workspace(
            job_paths=job_paths,
            keep_output=False,
            keep_runner_files=False,
        )

    _dispatch_terminal_webhook(job_id)
    raise RuntimeError(last_error_message)
