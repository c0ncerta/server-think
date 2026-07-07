import shutil
from dataclasses import dataclass
from pathlib import Path

from app.config import settings
from app.utils.paths import ensure_directory


@dataclass(frozen=True)
class JobPaths:
    base_dir: Path
    tmp_dir: Path
    subtitles_dir: Path
    output_dir: Path
    payload_file: Path
    result_file: Path


def ensure_job_paths(tenant_id: str, job_id: str) -> JobPaths:
    base_dir = settings.tenants_dir / tenant_id / "jobs" / job_id
    tmp_dir = base_dir / "tmp"
    subtitles_dir = base_dir / "subtitles"
    output_dir = base_dir / "output"

    for directory in (base_dir, tmp_dir, subtitles_dir, output_dir):
        ensure_directory(directory)

    return JobPaths(
        base_dir=base_dir,
        tmp_dir=tmp_dir,
        subtitles_dir=subtitles_dir,
        output_dir=output_dir,
        payload_file=base_dir / "payload.json",
        result_file=base_dir / "runner_result.json",
    )


def reset_job_runtime_paths(job_paths: JobPaths) -> None:
    for directory in (job_paths.tmp_dir, job_paths.subtitles_dir, job_paths.output_dir):
        if directory.exists():
            shutil.rmtree(directory, ignore_errors=True)
        ensure_directory(directory)
    job_paths.result_file.unlink(missing_ok=True)


def cleanup_job_workspace(
    *,
    job_paths: JobPaths,
    keep_output: bool,
    keep_runner_files: bool,
) -> None:
    for directory in (job_paths.tmp_dir, job_paths.subtitles_dir):
        if directory.exists():
            shutil.rmtree(directory, ignore_errors=True)

    if not keep_runner_files:
        for file_path in (job_paths.payload_file, job_paths.result_file):
            file_path.unlink(missing_ok=True)

    if not keep_output and job_paths.output_dir.exists():
        shutil.rmtree(job_paths.output_dir, ignore_errors=True)
