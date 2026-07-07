"""add ingest diagnostics runs table for refresh observability history

Revision ID: 0003_ingest_diagnostics_runs
Revises: 0002_evaluation_reports
Create Date: 2026-03-06 21:45:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '0003_ingest_diagnostics_runs'
down_revision: Union[str, Sequence[str], None] = '0002_evaluation_reports'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'ingest_diagnostics_runs',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('refreshed_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('season', sa.Integer(), nullable=False),
        sa.Column(
            'competitions',
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            'markets',
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column('refresh_matches', sa.Boolean(), nullable=False, server_default=sa.text('true')),
        sa.Column('refresh_odds', sa.Boolean(), nullable=False, server_default=sa.text('true')),
        sa.Column(
            'warnings',
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            'diagnostics_version',
            sa.Text(),
            nullable=False,
            server_default=sa.text("'v1'"),
        ),
        sa.Column(
            'diagnostics_summary',
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            'diagnostics_payload',
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column('matches_upserted_total', sa.Integer(), nullable=False, server_default=sa.text('0')),
        sa.Column('odds_snapshots_inserted_total', sa.Integer(), nullable=False, server_default=sa.text('0')),
        sa.Column('odds_discard_total', sa.Integer(), nullable=False, server_default=sa.text('0')),
        sa.Column('odds_rate_limited_runs', sa.Integer(), nullable=False, server_default=sa.text('0')),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.PrimaryKeyConstraint('id'),
    )

    op.execute('CREATE INDEX ix_ingest_diagnostics_runs_created_at ON ingest_diagnostics_runs (created_at DESC)')
    op.execute(
        'CREATE INDEX ix_ingest_diagnostics_runs_version_created '
        'ON ingest_diagnostics_runs (diagnostics_version, created_at DESC)'
    )


def downgrade() -> None:
    op.execute('DROP INDEX IF EXISTS ix_ingest_diagnostics_runs_version_created')
    op.execute('DROP INDEX IF EXISTS ix_ingest_diagnostics_runs_created_at')
    op.drop_table('ingest_diagnostics_runs')
