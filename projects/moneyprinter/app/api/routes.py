from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import FileResponse
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import settings
from app.dependencies import AuthenticatedTenant, get_db, require_authenticated_tenant
from app.queue import ping_redis
from app.schemas import (
    HealthResponse,
    JobLogsResponse,
    JobQueuedResponse,
    JobStatusResponse,
    JobSubmitRequest,
)
from app.services.job_service import (
    QueueUnavailableError,
    build_logs_response,
    build_status_response,
    create_job_and_enqueue,
    get_job_for_tenant,
)


router = APIRouter()


@router.get("/health", response_model=HealthResponse, tags=["health"])
def healthcheck(db: Session = Depends(get_db)) -> HealthResponse:
    sqlite_status = "ok"
    redis_status = "ok"

    try:
        db.execute(text("SELECT 1"))
    except Exception:
        sqlite_status = "error"

    try:
        ping_redis()
    except RedisError:
        redis_status = "error"

    overall = "ok" if sqlite_status == "ok" and redis_status == "ok" else "degraded"

    return HealthResponse(
        status=overall,
        sqlite=sqlite_status,
        redis=redis_status,
        backend_path=str(settings.upstream_backend_path),
        backend_exists=settings.upstream_backend_path.exists(),
    )


def _submit_job(
    *,
    payload: JobSubmitRequest,
    db: Session,
    principal: AuthenticatedTenant,
) -> JobQueuedResponse:
    try:
        job = create_job_and_enqueue(
            db=db,
            tenant=principal.tenant,
            payload=payload.model_dump(mode="json", exclude_none=True),
        )
    except QueueUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc

    return JobQueuedResponse(job_id=job.id, status="queued")


@router.post(
    "/api/v1/jobs",
    response_model=JobQueuedResponse,
    status_code=status.HTTP_202_ACCEPTED,
    tags=["jobs"],
)
def submit_job(
    payload: JobSubmitRequest,
    db: Session = Depends(get_db),
    principal: AuthenticatedTenant = Depends(require_authenticated_tenant),
) -> JobQueuedResponse:
    return _submit_job(payload=payload, db=db, principal=principal)


@router.post(
    "/api/generate",
    response_model=JobQueuedResponse,
    status_code=status.HTTP_202_ACCEPTED,
    include_in_schema=False,
)
def submit_job_legacy(
    payload: JobSubmitRequest,
    db: Session = Depends(get_db),
    principal: AuthenticatedTenant = Depends(require_authenticated_tenant),
) -> JobQueuedResponse:
    return _submit_job(payload=payload, db=db, principal=principal)


def _get_status(
    *,
    job_id: str,
    request: Request,
    db: Session,
    principal: AuthenticatedTenant,
) -> JobStatusResponse:
    job = get_job_for_tenant(db, tenant_id=principal.tenant.id, job_id=job_id)
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Job not found.",
        )
    return build_status_response(job, request)


@router.get("/api/v1/status/{job_id}", response_model=JobStatusResponse, tags=["jobs"])
def get_status(
    job_id: str,
    request: Request,
    db: Session = Depends(get_db),
    principal: AuthenticatedTenant = Depends(require_authenticated_tenant),
) -> JobStatusResponse:
    return _get_status(job_id=job_id, request=request, db=db, principal=principal)


@router.get("/status/{job_id}", response_model=JobStatusResponse, include_in_schema=False)
def get_status_legacy(
    job_id: str,
    request: Request,
    db: Session = Depends(get_db),
    principal: AuthenticatedTenant = Depends(require_authenticated_tenant),
) -> JobStatusResponse:
    return _get_status(job_id=job_id, request=request, db=db, principal=principal)


@router.get("/api/jobs/{job_id}", response_model=JobStatusResponse, include_in_schema=False)
def get_status_compat(
    job_id: str,
    request: Request,
    db: Session = Depends(get_db),
    principal: AuthenticatedTenant = Depends(require_authenticated_tenant),
) -> JobStatusResponse:
    return _get_status(job_id=job_id, request=request, db=db, principal=principal)


@router.get("/api/v1/jobs/{job_id}/logs", response_model=JobLogsResponse, tags=["jobs"])
def get_job_logs(
    job_id: str,
    db: Session = Depends(get_db),
    principal: AuthenticatedTenant = Depends(require_authenticated_tenant),
) -> JobLogsResponse:
    job = get_job_for_tenant(db, tenant_id=principal.tenant.id, job_id=job_id)
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Job not found.",
        )
    return build_logs_response(job)


def _download_job(
    *,
    job_id: str,
    db: Session,
    principal: AuthenticatedTenant,
):
    job = get_job_for_tenant(db, tenant_id=principal.tenant.id, job_id=job_id)
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Job not found.",
        )

    if job.status != "completed":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Job is not completed yet.",
        )

    if not job.output_path:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Rendered file path is missing.",
        )

    output_path = Path(job.output_path).expanduser().resolve()
    if not output_path.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Rendered file does not exist on disk.",
        )

    return FileResponse(
        path=str(output_path),
        media_type="video/mp4",
        filename=f"{job.id}.mp4",
    )


@router.get("/api/v1/download/{job_id}", name="download_job", tags=["jobs"])
def download_job(
    job_id: str,
    db: Session = Depends(get_db),
    principal: AuthenticatedTenant = Depends(require_authenticated_tenant),
):
    return _download_job(job_id=job_id, db=db, principal=principal)


@router.get("/download/{job_id}", include_in_schema=False)
def download_job_legacy(
    job_id: str,
    db: Session = Depends(get_db),
    principal: AuthenticatedTenant = Depends(require_authenticated_tenant),
):
    return _download_job(job_id=job_id, db=db, principal=principal)


@router.get("/api/download/{job_id}", include_in_schema=False)
def download_job_compat(
    job_id: str,
    db: Session = Depends(get_db),
    principal: AuthenticatedTenant = Depends(require_authenticated_tenant),
):
    return _download_job(job_id=job_id, db=db, principal=principal)
