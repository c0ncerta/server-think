from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, Text, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base


class SportmonksFixtureRaw(Base):
    __tablename__ = 'sportmonks_fixture_raw'
    __table_args__ = (
        Index(
            'ix_sportmonks_fixture_raw_comp_season_kickoff',
            'competition_code',
            'season_year',
            'kickoff_utc',
        ),
        Index('ix_sportmonks_fixture_raw_ingested', text('ingested_at DESC')),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    provider_fixture_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    competition_code: Mapped[str] = mapped_column(Text, nullable=False)
    season_year: Mapped[int] = mapped_column(Integer, nullable=False)
    kickoff_utc: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    home_team_name: Mapped[str] = mapped_column(Text, nullable=False)
    away_team_name: Mapped[str] = mapped_column(Text, nullable=False)
    home_xg: Mapped[float | None] = mapped_column(Float, nullable=True)
    away_xg: Mapped[float | None] = mapped_column(Float, nullable=True)
    raw_payload: Mapped[dict] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
    )
    payload_hash: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default='sportmonks',
        server_default=text("'sportmonks'"),
    )
    ingested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    metrics: Mapped[list['SportmonksMetricSnapshot']] = relationship(
        'SportmonksMetricSnapshot', back_populates='fixture_raw',
    )


class SportmonksMetricSnapshot(Base):
    __tablename__ = 'sportmonks_metric_snapshots'
    __table_args__ = (
        UniqueConstraint(
            'fixture_raw_id',
            'metric_key',
            'side',
            'period_key',
            'participant_name',
            name='uq_sportmonks_metric_snapshot_unique',
        ),
        Index(
            'ix_sportmonks_metric_snapshots_fixture_metric',
            'provider_fixture_id',
            'metric_key',
            text('ingested_at DESC'),
        ),
        Index(
            'ix_sportmonks_metric_snapshots_comp_season_metric',
            'competition_code',
            'season_year',
            'metric_key',
            text('ingested_at DESC'),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    fixture_raw_id: Mapped[int] = mapped_column(
        ForeignKey('sportmonks_fixture_raw.id', ondelete='CASCADE'),
        nullable=False,
    )
    provider_fixture_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    competition_code: Mapped[str] = mapped_column(Text, nullable=False)
    season_year: Mapped[int] = mapped_column(Integer, nullable=False)
    metric_key: Mapped[str] = mapped_column(Text, nullable=False)
    side: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default='',
        server_default=text("''"),
    )
    period_key: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default='',
        server_default=text("''"),
    )
    participant_scope: Mapped[str | None] = mapped_column(Text, nullable=True)
    participant_name: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default='',
        server_default=text("''"),
    )
    metric_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    source_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    ingested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    fixture_raw: Mapped[SportmonksFixtureRaw] = relationship('SportmonksFixtureRaw', back_populates='metrics')


class EvaluationReport(Base):
    __tablename__ = 'evaluation_reports'
    __table_args__ = (
        Index('ix_evaluation_reports_created_at', text('created_at DESC')),
        Index('ix_evaluation_reports_type_created', 'report_type', text('created_at DESC')),
        Index(
            'ix_evaluation_reports_signature_generated',
            'report_type',
            'window_from',
            'window_to',
            'entry_hours_before_kickoff',
            text('generated_at DESC'),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    report_type: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default='structure_penalty_eval',
        server_default=text("'structure_penalty_eval'"),
    )
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    window_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    window_to: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    entry_hours_before_kickoff: Mapped[float] = mapped_column(
        Float,
        nullable=False,
        default=6.0,
        server_default=text('6.0'),
    )
    competitions: Mapped[list[str]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        server_default=text("'[]'::jsonb"),
    )
    matches_considered: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=text('0'),
    )
    picks: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text('0'))
    hit_rate: Mapped[float] = mapped_column(Float, nullable=False, default=0.0, server_default=text('0.0'))
    roi_pct: Mapped[float] = mapped_column(Float, nullable=False, default=0.0, server_default=text('0.0'))
    avg_clv_proxy_pct: Mapped[float] = mapped_column(Float, nullable=False, default=0.0, server_default=text('0.0'))
    report_payload: Mapped[dict] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )


class IngestDiagnosticsRun(Base):
    __tablename__ = 'ingest_diagnostics_runs'
    __table_args__ = (
        Index('ix_ingest_diagnostics_runs_created_at', text('created_at DESC')),
        Index('ix_ingest_diagnostics_runs_version_created', 'diagnostics_version', text('created_at DESC')),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    refreshed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    season: Mapped[int] = mapped_column(Integer, nullable=False)
    competitions: Mapped[list[str]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        server_default=text("'[]'::jsonb"),
    )
    markets: Mapped[list[str]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        server_default=text("'[]'::jsonb"),
    )
    refresh_matches: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=text('true'))
    refresh_odds: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=text('true'))
    warnings: Mapped[list[str]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        server_default=text("'[]'::jsonb"),
    )
    diagnostics_version: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default='v1',
        server_default=text("'v1'"),
    )
    diagnostics_summary: Mapped[dict] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
    )
    diagnostics_payload: Mapped[dict] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
    )
    matches_upserted_total: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text('0'))
    odds_snapshots_inserted_total: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text('0'))
    odds_discard_total: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text('0'))
    odds_rate_limited_runs: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text('0'))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )


__all__ = ['EvaluationReport', 'IngestDiagnosticsRun', 'SportmonksFixtureRaw', 'SportmonksMetricSnapshot']
