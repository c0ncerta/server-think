"""add sportmonks staging tables for raw fixtures and normalized metrics

Revision ID: 0004_sportmonks_staging
Revises: 0003_ingest_diagnostics_runs
Create Date: 2026-03-08 21:10:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '0004_sportmonks_staging'
down_revision: Union[str, Sequence[str], None] = '0003_ingest_diagnostics_runs'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'sportmonks_fixture_raw',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('provider_fixture_id', sa.Text(), nullable=True),
        sa.Column('competition_code', sa.Text(), nullable=False),
        sa.Column('season_year', sa.Integer(), nullable=False),
        sa.Column('kickoff_utc', sa.DateTime(timezone=True), nullable=True),
        sa.Column('home_team_name', sa.Text(), nullable=False),
        sa.Column('away_team_name', sa.Text(), nullable=False),
        sa.Column('home_xg', sa.Float(), nullable=True),
        sa.Column('away_xg', sa.Float(), nullable=True),
        sa.Column(
            'raw_payload',
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column('payload_hash', sa.Text(), nullable=False),
        sa.Column('source', sa.Text(), nullable=False, server_default=sa.text("'sportmonks'")),
        sa.Column('ingested_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint(
            'provider_fixture_id',
            'payload_hash',
            name='uq_sportmonks_fixture_raw_fixture_hash',
        ),
    )
    op.create_index(
        'ix_sportmonks_fixture_raw_comp_season_kickoff',
        'sportmonks_fixture_raw',
        ['competition_code', 'season_year', 'kickoff_utc'],
    )
    op.execute(
        'CREATE INDEX ix_sportmonks_fixture_raw_ingested '
        'ON sportmonks_fixture_raw (ingested_at DESC)'
    )

    op.create_table(
        'sportmonks_metric_snapshots',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('fixture_raw_id', sa.Integer(), nullable=False),
        sa.Column('provider_fixture_id', sa.Text(), nullable=True),
        sa.Column('competition_code', sa.Text(), nullable=False),
        sa.Column('season_year', sa.Integer(), nullable=False),
        sa.Column('metric_key', sa.Text(), nullable=False),
        sa.Column('side', sa.Text(), nullable=False, server_default=sa.text("''")),
        sa.Column('period_key', sa.Text(), nullable=False, server_default=sa.text("''")),
        sa.Column('participant_scope', sa.Text(), nullable=True),
        sa.Column('participant_name', sa.Text(), nullable=False, server_default=sa.text("''")),
        sa.Column('metric_value', sa.Float(), nullable=True),
        sa.Column('source_path', sa.Text(), nullable=True),
        sa.Column('ingested_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.ForeignKeyConstraint(
            ['fixture_raw_id'],
            ['sportmonks_fixture_raw.id'],
            ondelete='CASCADE',
        ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint(
            'fixture_raw_id',
            'metric_key',
            'side',
            'period_key',
            'participant_name',
            name='uq_sportmonks_metric_snapshot_unique',
        ),
    )
    op.execute(
        'CREATE INDEX ix_sportmonks_metric_snapshots_fixture_metric '
        'ON sportmonks_metric_snapshots (provider_fixture_id, metric_key, ingested_at DESC)'
    )
    op.execute(
        'CREATE INDEX ix_sportmonks_metric_snapshots_comp_season_metric '
        'ON sportmonks_metric_snapshots (competition_code, season_year, metric_key, ingested_at DESC)'
    )


def downgrade() -> None:
    op.execute('DROP INDEX IF EXISTS ix_sportmonks_metric_snapshots_comp_season_metric')
    op.execute('DROP INDEX IF EXISTS ix_sportmonks_metric_snapshots_fixture_metric')
    op.drop_table('sportmonks_metric_snapshots')

    op.execute('DROP INDEX IF EXISTS ix_sportmonks_fixture_raw_ingested')
    op.drop_index('ix_sportmonks_fixture_raw_comp_season_kickoff', table_name='sportmonks_fixture_raw')
    op.drop_table('sportmonks_fixture_raw')
