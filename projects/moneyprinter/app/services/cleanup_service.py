import shutil
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Job, utcnow


TERMINAL_STATUSES = {"completed", "failed"}


@dataclass
class CleanupResult:
    deleted_jobs: int
    deleted_directories: int


def cleanup_expired_jobs(db: Session) -> CleanupResult:
    cutoff = utcnow() - timedelta(hours=settings.job_retention_hours)
    stmt = select(Job).where(
        Job.status.in_(TERMINAL_STATUSES),
        Job.completed_at.is_not(None),
        Job.completed_at < cutoff,
    )
    jobs = db.scalars(stmt).all()

    deleted_dirs = 0
    for job in jobs:
        job_dir = settings.tenants_dir / job.tenant_id / "jobs" / job.id
        if job_dir.exists():
            shutil.rmtree(job_dir, ignore_errors=True)
            deleted_dirs += 1
        db.delete(job)

    db.commit()
    return CleanupResult(
        deleted_jobs=len(jobs),
        deleted_directories=deleted_dirs,
    )
