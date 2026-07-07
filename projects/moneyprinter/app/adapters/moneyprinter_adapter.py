import json
import os
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.config import settings
from app.schemas import RenderRunnerResult
from app.services.storage_service import JobPaths


@dataclass
class RenderExecutionResult:
    output_path: str
    raw_result: dict[str, Any]
    stdout: str
    stderr: str
    duration_seconds: float | None
    audio_duration_seconds: float | None
    tts_provider: str
    render_provider: str


class RenderExecutionError(RuntimeError):
    def __init__(
        self,
        message: str,
        *,
        stdout: str = "",
        stderr: str = "",
        raw_result: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.stdout = stdout
        self.stderr = stderr
        self.raw_result = raw_result or {}


RESULT_FILE_EXIT_GRACE_SECONDS = 15


def _read_runner_payload(result_file: Path) -> dict[str, Any] | None:
    if not result_file.exists():
        return None

    try:
        runner_result = RenderRunnerResult.model_validate_json(
            result_file.read_text(encoding="utf-8")
        )
        return runner_result.model_dump(mode="json")
    except Exception:
        return None


def render_job_with_moneyprinter(
    job_id: str,
    tenant_id: str,
    payload: dict[str, Any],
    job_paths: JobPaths,
) -> RenderExecutionResult:
    job_paths.base_dir.mkdir(parents=True, exist_ok=True)
    job_paths.payload_file.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    command = [
        sys.executable,
        "-m",
        "app.adapters.render_runner",
        "--backend-path",
        str(settings.upstream_backend_path),
        "--payload-file",
        str(job_paths.payload_file),
        "--result-file",
        str(job_paths.result_file),
        "--tmp-dir",
        str(job_paths.tmp_dir),
        "--subtitles-dir",
        str(job_paths.subtitles_dir),
        "--output-dir",
        str(job_paths.output_dir),
        "--songs-dir",
        str(settings.effective_songs_dir),
        "--env-file",
        str(settings.env_file_path),
        "--job-id",
        job_id,
        "--tenant-id",
        tenant_id,
    ]

    env = os.environ.copy()
    env["PYTHONUNBUFFERED"] = "1"

    process = subprocess.Popen(
        command,
        cwd=str(settings.base_dir),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    deadline = time.monotonic() + settings.runner_timeout_seconds
    result_seen_at: float | None = None
    runner_payload: dict[str, Any] | None = None

    while True:
        if process.poll() is not None:
            break

        if time.monotonic() > deadline:
            process.kill()
            stdout, stderr = process.communicate()
            raise RenderExecutionError(
                f"Render timed out after {settings.runner_timeout_seconds} seconds.",
                stdout=stdout,
                stderr=stderr,
            )

        candidate_payload = _read_runner_payload(job_paths.result_file)
        if candidate_payload is not None:
            runner_payload = candidate_payload
            if result_seen_at is None:
                result_seen_at = time.monotonic()
            elif time.monotonic() - result_seen_at >= RESULT_FILE_EXIT_GRACE_SECONDS:
                process.terminate()
                try:
                    stdout, stderr = process.communicate(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    stdout, stderr = process.communicate()
                completed = subprocess.CompletedProcess(
                    args=command,
                    returncode=process.returncode if process.returncode is not None else 0,
                    stdout=stdout,
                    stderr=stderr,
                )
                break

        time.sleep(1)
    else:
        completed = subprocess.CompletedProcess(args=command, returncode=1, stdout="", stderr="")

    if process.poll() is not None:
        stdout, stderr = process.communicate()
        completed = subprocess.CompletedProcess(
            args=command,
            returncode=process.returncode if process.returncode is not None else 0,
            stdout=stdout,
            stderr=stderr,
        )

    if runner_payload is None:
        runner_payload = _read_runner_payload(job_paths.result_file)

    if runner_payload is None:
        stderr = completed.stderr.strip()
        raise RenderExecutionError(
            "Render runner did not produce a parseable result file."
            + (f" stderr: {stderr}" if stderr else ""),
            stdout=completed.stdout,
            stderr=completed.stderr,
        )

    result = RenderRunnerResult.model_validate(runner_payload)

    if completed.returncode != 0 or not result.ok:
        error_message = result.error or completed.stderr.strip() or "MoneyPrinter render failed."
        raise RenderExecutionError(
            error_message,
            stdout=completed.stdout,
            stderr=completed.stderr,
            raw_result=runner_payload,
        )

    if not result.output_path:
        raise RenderExecutionError(
            "Render runner finished without output_path.",
            stdout=completed.stdout,
            stderr=completed.stderr,
            raw_result=runner_payload,
        )

    output_path = Path(result.output_path).expanduser().resolve()
    if not output_path.exists():
        raise RenderExecutionError(
            f"Rendered video not found at {output_path}.",
            stdout=completed.stdout,
            stderr=completed.stderr,
            raw_result=runner_payload,
        )

    details = result.details or {}
    return RenderExecutionResult(
        output_path=str(output_path),
        raw_result=runner_payload,
        stdout=completed.stdout,
        stderr=completed.stderr,
        duration_seconds=details.get("video_duration_seconds"),
        audio_duration_seconds=details.get("audio_duration_seconds"),
        tts_provider=str(details.get("tts_provider", payload.get("tts_provider", "tiktok"))),
        render_provider=str(details.get("render_provider", "moneyprinter")),
    )
