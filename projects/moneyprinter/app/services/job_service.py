from copy import deepcopy
from datetime import datetime
import hashlib
from uuid import uuid4

from fastapi import Request
from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Job, Tenant, utcnow
from app.queue import enqueue_generation_job, ping_redis
from app.schemas import JobLogsResponse, JobStatusResponse
from app.services.webhook_service import build_download_url


class QueueUnavailableError(RuntimeError):
    pass


VOICE_ALIASES = {
    "female": "en_us_001",
    "male 1": "en_us_006",
    "male 2": "en_us_007",
    "male 3": "en_us_009",
    "male 4": "en_us_010",
}
DEFAULT_VOICE = "en_us_001"


def normalize_subtitles_position(value: str | None) -> str:
    if not value:
        return "center,top"

    raw = value.strip()
    if "," in raw:
        horizontal, vertical = [part.strip().lower() for part in raw.split(",", 1)]
        return f"{horizontal},{vertical}"

    if "·" in raw:
        horizontal, vertical = [part.strip().lower() for part in raw.split("·", 1)]
        return f"{horizontal},{vertical}"

    return "center,top"


def normalize_voice(value: str | None) -> str | None:
    if not value:
        return DEFAULT_VOICE

    normalized = value.strip().lower()
    resolved = VOICE_ALIASES.get(normalized, value)
    return resolved or DEFAULT_VOICE


def sanitize_job_payload(payload: dict) -> dict:
    normalized = dict(payload)

    if "outputDir" in normalized:
        normalized.pop("outputDir", None)

    if normalized.get("subtitleColor") and not normalized.get("color"):
        normalized["color"] = normalized["subtitleColor"]

    if normalized.get("uploadToYouTube") is not None and normalized.get("automateYoutubeUpload") is None:
        normalized["automateYoutubeUpload"] = normalized["uploadToYouTube"]

    if normalized.get("ollamaModel") and not normalized.get("aiModel"):
        normalized["aiModel"] = normalized["ollamaModel"]

    normalized["subtitlesPosition"] = normalize_subtitles_position(normalized.get("subtitlesPosition"))
    normalized["voice"] = normalize_voice(normalized.get("voice"))
    normalized["subtitle_style"] = normalized.get("subtitle_style", "classic")
    normalized["stock_provider"] = normalized.get("stock_provider", "pexels")
    normalized["channel"] = str(normalized.get("channel") or settings.default_channel)
    normalized["title_variants"] = (
        normalized.get("title_variants")
        if isinstance(normalized.get("title_variants"), list)
        else []
    )
    normalized["hashtags"] = (
        normalized.get("hashtags")
        if isinstance(normalized.get("hashtags"), list)
        else []
    )
    normalized["min_duration_seconds"] = int(
        normalized.get("min_duration_seconds") or settings.default_min_duration_seconds
    )

    if normalized.get("best_title") and not normalized.get("title"):
        normalized["title"] = normalized["best_title"]
    if normalized.get("title") and not normalized.get("best_title"):
        normalized["best_title"] = normalized["title"]
    if normalized.get("best_title") and not normalized["title_variants"]:
        normalized["title_variants"] = [normalized["best_title"]]

    tags_value = normalized.get("tags")
    if isinstance(tags_value, list):
        normalized["tags"] = [str(tag).strip() for tag in tags_value if str(tag).strip()]
    elif isinstance(normalized.get("tags_csv"), str) and normalized["tags_csv"].strip():
        normalized["tags"] = [tag.strip() for tag in normalized["tags_csv"].split(",") if tag.strip()]
    else:
        normalized["tags"] = []

    if not normalized.get("tags_csv") and normalized["tags"]:
        normalized["tags_csv"] = ",".join(normalized["tags"])

    if not normalized.get("content_hash"):
        hash_source = f"{normalized.get('best_title') or normalized.get('title') or ''}::{normalized.get('script') or ''}"
        normalized["content_hash"] = hashlib.sha256(hash_source.encode("utf-8")).hexdigest()

    return normalized


def create_job_and_enqueue(db: Session, tenant: Tenant, payload: dict) -> Job:
    try:
        ping_redis()
    except RedisError as exc:
        raise QueueUnavailableError("Redis is unavailable. Try again later.") from exc

    normalized_payload = sanitize_job_payload(payload)
    webhook_url = normalized_payload.get("webhook_url")
    tts_provider = "elevenlabs" if normalized_payload.get("elevenlabs_api_key") and normalized_payload.get("voice_id") else "tiktok"

    job = Job(
        id=str(uuid4()),
        tenant_id=tenant.id,
        status="queued",
        phase="queued",
        payload_json=normalized_payload,
        webhook_url=str(webhook_url) if webhook_url else None,
        webhook_status="pending" if webhook_url else "disabled",
        min_duration_seconds=int(normalized_payload["min_duration_seconds"]),
        render_provider="moneyprinter",
        tts_provider=tts_provider,
        attempt_count=0,
        logs=None,
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    try:
        rq_job = enqueue_generation_job(job.id)
    except RedisError as exc:
        db.delete(job)
        db.commit()
        raise QueueUnavailableError("Could not enqueue job because Redis is unavailable.") from exc

    job.rq_job_id = rq_job.id
    db.commit()
    db.refresh(job)
    return job


def get_job_for_tenant(db: Session, tenant_id: str, job_id: str) -> Job | None:
    stmt = select(Job).where(Job.id == job_id, Job.tenant_id == tenant_id)
    return db.scalars(stmt).first()


def set_job_phase(db: Session, job: Job, phase: str) -> None:
    job.phase = phase
    db.commit()
    db.refresh(job)


def increment_job_attempt(db: Session, job: Job) -> None:
    job.attempt_count = int(job.attempt_count or 0) + 1
    db.commit()
    db.refresh(job)


def mark_job_processing(db: Session, job: Job, phase: str = "preparing") -> None:
    job.status = "processing"
    job.phase = phase
    if job.started_at is None:
        job.started_at = utcnow()
    job.error_message = None
    db.commit()
    db.refresh(job)


def mark_job_completed(db: Session, job: Job, output_path: str) -> None:
    job.status = "completed"
    job.phase = "finished"
    job.output_path = output_path
    job.error_message = None
    job.completed_at = utcnow()
    db.commit()
    db.refresh(job)


def mark_job_failed(db: Session, job: Job, error_message: str) -> None:
    job.status = "failed"
    job.phase = "error"
    job.error_message = error_message
    job.last_error_at = utcnow()
    job.completed_at = utcnow()
    db.commit()
    db.refresh(job)


def set_webhook_status(db: Session, job: Job, status_value: str) -> None:
    job.webhook_status = status_value
    db.commit()
    db.refresh(job)


def set_job_logs(db: Session, job: Job, logs: dict | None) -> None:
    job.logs = deepcopy(logs) if logs is not None else None
    db.commit()
    db.refresh(job)


def append_job_logs(db: Session, job: Job, key: str, value) -> None:
    current_logs = deepcopy(job.logs or {})
    bucket = list(current_logs.get(key, []))
    bucket.append(value)
    current_logs[key] = bucket
    job.logs = current_logs
    db.commit()
    db.refresh(job)


def build_status_response(job: Job, request: Request) -> JobStatusResponse:
    public_status = "processing" if job.status in {"queued", "processing"} else job.status
    download_url = None
    if job.status == "completed":
        try:
            download_url = str(request.url_for("download_job", job_id=job.id))
        except Exception:
            download_url = build_download_url(job.id)

    return JobStatusResponse(
        job_id=job.id,
        status=public_status,
        phase=job.phase,
        download_url=download_url,
        error_message=job.error_message,
        webhook_status=job.webhook_status,
        attempt_count=job.attempt_count,
        logs_available=bool(job.logs),
        created_at=job.created_at,
        started_at=job.started_at,
        completed_at=job.completed_at,
    )


def build_logs_response(job: Job) -> JobLogsResponse:
    return JobLogsResponse(
        job_id=job.id,
        status=job.status,
        phase=job.phase,
        attempt_count=job.attempt_count,
        webhook_status=job.webhook_status,
        logs=job.logs,
        created_at=job.created_at,
        completed_at=job.completed_at,
    )


def estimate_script_duration_seconds(script: str) -> float:
    words = len([word for word in script.split() if word.strip()])
    if words == 0:
        return 0.0
    return words / 2.5


def build_extended_script(script: str, subject: str, target_seconds: int) -> str:
    target_words = max(int(target_seconds * 2.5), 1)
    current_words = len([word for word in script.split() if word.strip()])
    if current_words >= target_words:
        return script

    outro_sentence = (
        f" One more thing about {subject}: it always ends with a small twist that makes the whole story funnier."
    )
    extended = script.strip()
    while len([word for word in extended.split() if word.strip()]) < target_words:
        extended += outro_sentence
    return extended.strip()


def build_retry_payload(payload: dict, attempt_number: int, min_duration_seconds: int) -> dict:
    next_payload = deepcopy(payload)
    subject = str(next_payload.get("videoSubject", "the topic"))

    if next_payload.get("script"):
        next_payload["script"] = build_extended_script(
            str(next_payload["script"]),
            subject=subject,
            target_seconds=min_duration_seconds,
        )
    else:
        existing_prompt = str(next_payload.get("customPrompt") or "").strip()
        retry_instruction = (
            f" Ensure the script lasts at least {min_duration_seconds} seconds when spoken. "
            "Make it slightly longer, richer, and add a memorable outro."
        )
        next_payload["customPrompt"] = f"{existing_prompt} {retry_instruction}".strip()
        next_payload["paragraphNumber"] = max(int(next_payload.get("paragraphNumber", 1)), 2 + attempt_number - 1)

    return next_payload


def serialize_datetime(value: datetime | None) -> str | None:
    return value.isoformat() if value else None
