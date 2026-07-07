from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import requests

from app.config import settings
from app.models import Job


REDACTED_KEYS = {
    "elevenlabs_api_key",
    "voice_id",
    "webhook_url",
    "moneyprinter_api_key",
    "api_key",
    "x-api-key",
}


@dataclass
class WebhookDispatchResult:
    ok: bool
    status: str
    attempts: list[dict[str, Any]]


def _is_webhook_allowed(webhook_url: str) -> bool:
    parsed = urlparse(webhook_url)
    if parsed.scheme not in {"http", "https"}:
        return False

    allowlist = settings.allowed_webhook_hosts
    if not allowlist:
        return True

    hostname = (parsed.hostname or "").lower()
    return hostname in allowlist


def build_download_url(job_id: str) -> str:
    return f"{settings.public_base_url.rstrip('/')}/api/v1/download/{job_id}"


def _sanitize_payload_metadata(payload: dict[str, Any]) -> dict[str, Any]:
    sanitized = {
        key: value
        for key, value in payload.items()
        if key not in REDACTED_KEYS
    }

    if sanitized.get("best_title") and not sanitized.get("title"):
        sanitized["title"] = sanitized["best_title"]
    if sanitized.get("title") and not sanitized.get("best_title"):
        sanitized["best_title"] = sanitized["title"]

    return sanitized


def _find_last_attempt(job: Job) -> dict[str, Any]:
    attempts = (job.logs or {}).get("attempts", [])
    if isinstance(attempts, list) and attempts:
        for attempt in reversed(attempts):
            if isinstance(attempt, dict):
                return attempt
    return {}


def _build_render_metrics(job: Job) -> dict[str, Any]:
    attempt = _find_last_attempt(job)
    runner_result = attempt.get("runner_result", {}) if isinstance(attempt, dict) else {}
    details = runner_result.get("details", {}) if isinstance(runner_result, dict) else {}

    output_path = (
        attempt.get("output_path")
        or details.get("output_path")
        or job.output_path
    )
    file_size_bytes = None
    if output_path:
        path = Path(str(output_path)).expanduser().resolve()
        if path.exists():
            file_size_bytes = path.stat().st_size

    return {
        "video_duration_seconds": (
            attempt.get("video_duration_seconds")
            or details.get("video_duration_seconds")
            or attempt.get("duration_seconds")
        ),
        "audio_duration_seconds": (
            attempt.get("audio_duration_seconds")
            or details.get("audio_duration_seconds")
        ),
        "file_size_bytes": file_size_bytes,
    }


def build_webhook_payload(job: Job) -> dict[str, Any]:
    payload_metadata = _sanitize_payload_metadata(dict(job.payload_json or {}))
    render_metrics = _build_render_metrics(job)

    return {
        "job_id": job.id,
        "status": job.status,
        "phase": job.phase,
        "download_url": build_download_url(job.id) if job.status == "completed" else None,
        "error_message": job.error_message,
        "attempt_count": job.attempt_count,
        "tenant_id": job.tenant_id,
        "render_provider": job.render_provider,
        "tts_provider": job.tts_provider,
        "completed_at": job.completed_at.isoformat() if job.completed_at else None,
        **payload_metadata,
        **render_metrics,
    }


def send_job_webhook(job: Job) -> WebhookDispatchResult:
    if not job.webhook_url:
        return WebhookDispatchResult(ok=True, status="disabled", attempts=[])

    webhook_url = job.webhook_url
    if not _is_webhook_allowed(webhook_url):
        return WebhookDispatchResult(
            ok=False,
            status="failed",
            attempts=[
                {
                    "ok": False,
                    "error": "Webhook URL is not allowed.",
                    "url": webhook_url,
                }
            ],
        )

    payload = build_webhook_payload(job)
    attempts: list[dict[str, Any]] = []
    headers = {}
    if settings.outbound_webhook_secret:
        headers["X-MoneyPrinter-Webhook-Secret"] = settings.outbound_webhook_secret

    for attempt in range(1, settings.webhook_max_retries + 1):
        try:
            response = requests.post(
                webhook_url,
                json=payload,
                headers=headers,
                timeout=settings.webhook_timeout_seconds,
            )
            ok = 200 <= response.status_code < 300
            attempts.append(
                {
                    "attempt": attempt,
                    "ok": ok,
                    "status_code": response.status_code,
                    "response_excerpt": response.text[:500],
                }
            )
            if ok:
                return WebhookDispatchResult(ok=True, status="delivered", attempts=attempts)
        except Exception as exc:
            attempts.append(
                {
                    "attempt": attempt,
                    "ok": False,
                    "error": str(exc),
                }
            )

    return WebhookDispatchResult(ok=False, status="failed", attempts=attempts)
