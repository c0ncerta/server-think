from datetime import datetime
from typing import Any, Literal

from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field


class JobSubmitRequest(BaseModel):
    videoSubject: str = Field(..., min_length=1)
    script: str | None = None
    customPrompt: str | None = None
    title: str | None = None
    best_title: str | None = None
    title_variants: list[str] | None = None
    webhook_url: AnyHttpUrl | None = None
    min_duration_seconds: int | None = Field(default=None, ge=5, le=600)
    elevenlabs_api_key: str | None = None
    voice_id: str | None = None
    subtitle_style: Literal["classic", "hormozi"] = "classic"
    stock_provider: Literal["pexels", "pixabay"] = "pexels"
    description: str | None = None
    cta: str | None = None
    hashtags: list[str] | None = None
    tags: list[str] | None = None
    tags_csv: str | None = None
    category: str | None = None
    content_hash: str | None = None
    channel: str | None = None

    model_config = ConfigDict(extra="allow")


class JobQueuedResponse(BaseModel):
    job_id: str
    status: str


class JobStatusResponse(BaseModel):
    job_id: str
    status: str
    phase: str
    download_url: str | None = None
    error_message: str | None = None
    webhook_status: str
    attempt_count: int
    logs_available: bool
    created_at: datetime
    started_at: datetime | None = None
    completed_at: datetime | None = None


class JobLogsResponse(BaseModel):
    job_id: str
    status: str
    phase: str
    attempt_count: int
    webhook_status: str
    logs: dict[str, Any] | None = None
    created_at: datetime
    completed_at: datetime | None = None


class HealthResponse(BaseModel):
    status: str
    sqlite: str
    redis: str
    backend_path: str
    backend_exists: bool


class RenderRunnerResult(BaseModel):
    ok: bool
    output_path: str | None = None
    error: str | None = None
    traceback: str | None = None
    details: dict[str, Any] | None = None
