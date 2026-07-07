from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Index, Integer, JSON, Text, func, text
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class SecurityEvent(Base):
    __tablename__ = 'security_events'
    __table_args__ = (
        Index('ix_security_events_site_occurred', 'site_key', text('occurred_at DESC')),
        Index('ix_security_events_event_occurred', 'event', text('occurred_at DESC')),
        Index('ix_security_events_client_ip_occurred', 'client_ip', text('occurred_at DESC')),
        Index('ix_security_events_path_occurred', 'path', text('occurred_at DESC')),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    site_key: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default='apuesta',
        server_default=text("'apuesta'"),
    )
    source: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default='api',
        server_default=text("'api'"),
    )
    event: Mapped[str] = mapped_column(Text, nullable=False)
    outcome: Mapped[str] = mapped_column(Text, nullable=False)
    method: Mapped[str | None] = mapped_column(Text, nullable=True)
    path: Mapped[str | None] = mapped_column(Text, nullable=True)
    client_ip: Mapped[str | None] = mapped_column(Text, nullable=True)
    user_agent: Mapped[str | None] = mapped_column(Text, nullable=True)
    email: Mapped[str | None] = mapped_column(Text, nullable=True)
    status_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    perimeter_gate: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text('false'),
    )
    meta: Mapped[dict] = mapped_column(
        JSON,
        nullable=False,
        default=dict,
        server_default=text("'{}'"),
    )
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )


__all__ = ['SecurityEvent']
