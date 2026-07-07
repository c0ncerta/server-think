from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class SecurityEventIngestRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')

    site_key: str = Field(default='apuesta', min_length=1, max_length=64)
    source: str = Field(default='web', min_length=1, max_length=32)
    event: str = Field(min_length=1, max_length=128)
    outcome: str = Field(min_length=1, max_length=64)
    timestamp: datetime | None = None
    method: str | None = Field(default=None, min_length=1, max_length=16)
    path: str | None = Field(default=None, min_length=1, max_length=512)
    client_ip: str | None = Field(default=None, min_length=1, max_length=128)
    user_agent: str | None = Field(default=None, min_length=1, max_length=255)
    email: str | None = Field(default=None, min_length=3, max_length=320)
    status_code: int | None = Field(default=None, ge=100, le=599)
    perimeter_gate: bool = False
    meta: dict[str, Any] = Field(default_factory=dict)


class SecurityEventIngestResponse(BaseModel):
    model_config = ConfigDict(extra='forbid')

    ok: bool
    id: int


class TrafficTopMetricItem(BaseModel):
    model_config = ConfigDict(extra='forbid')

    value: str
    count: int = Field(ge=0)


class TrafficSite(BaseModel):
    model_config = ConfigDict(extra='forbid')

    key: str = Field(min_length=1, max_length=64)
    label: str = Field(min_length=1, max_length=120)


class TrafficEventItem(BaseModel):
    model_config = ConfigDict(extra='forbid')

    id: int = Field(gt=0)
    site_key: str = Field(min_length=1, max_length=64)
    timestamp: datetime
    source: str = Field(min_length=1, max_length=32)
    event: str = Field(min_length=1, max_length=128)
    outcome: str = Field(min_length=1, max_length=64)
    method: str | None = None
    path: str | None = None
    client_ip: str | None = None
    user_agent: str | None = None
    email: str | None = None
    status_code: int | None = Field(default=None, ge=100, le=599)
    perimeter_gate: bool = False
    meta: dict[str, Any] = Field(default_factory=dict)


class TrafficSummaryResponse(BaseModel):
    model_config = ConfigDict(extra='forbid')

    generated_at: datetime
    site_key: str = Field(min_length=1, max_length=64)
    window_hours: int = Field(ge=1, le=24 * 30)
    total_events: int = Field(ge=0)
    unique_ips: int = Field(ge=0)
    denied_events: int = Field(ge=0)
    rate_limited_events: int = Field(ge=0)
    top_paths: list[TrafficTopMetricItem] = Field(default_factory=list)
    top_ips: list[TrafficTopMetricItem] = Field(default_factory=list)
    top_events: list[TrafficTopMetricItem] = Field(default_factory=list)
    top_outcomes: list[TrafficTopMetricItem] = Field(default_factory=list)


class TrafficEventsResponse(BaseModel):
    model_config = ConfigDict(extra='forbid')

    generated_at: datetime
    site_key: str = Field(min_length=1, max_length=64)
    window_hours: int = Field(ge=1, le=24 * 30)
    limit: int = Field(ge=1, le=500)
    total: int = Field(ge=0)
    items: list[TrafficEventItem] = Field(default_factory=list)


class TrafficPurgeResponse(BaseModel):
    model_config = ConfigDict(extra='forbid')

    retention_days: int = Field(ge=1)
    matched_rows: int = Field(ge=0)
    deleted_rows: int = Field(ge=0)
    dry_run: bool


__all__ = [
    'SecurityEventIngestRequest',
    'SecurityEventIngestResponse',
    'TrafficEventItem',
    'TrafficEventsResponse',
    'TrafficPurgeResponse',
    'TrafficSite',
    'TrafficSummaryResponse',
    'TrafficTopMetricItem',
]
