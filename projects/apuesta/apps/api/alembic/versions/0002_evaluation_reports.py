"""add evaluation reports table for persisted backtest snapshots

Revision ID: 0002_evaluation_reports
Revises: 0001_initial
Create Date: 2026-03-06 21:05:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '0002_evaluation_reports'
down_revision: Union[str, Sequence[str], None] = '0001_initial'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'evaluation_reports',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column(
            'report_type',
            sa.Text(),
            nullable=False,
            server_default=sa.text("'structure_penalty_eval'"),
        ),
        sa.Column('generated_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('window_from', sa.DateTime(timezone=True), nullable=False),
        sa.Column('window_to', sa.DateTime(timezone=True), nullable=False),
        sa.Column('entry_hours_before_kickoff', sa.Float(), nullable=False, server_default=sa.text('6.0')),
        sa.Column(
            'competitions',
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column('matches_considered', sa.Integer(), nullable=False, server_default=sa.text('0')),
        sa.Column('picks', sa.Integer(), nullable=False, server_default=sa.text('0')),
        sa.Column('hit_rate', sa.Float(), nullable=False, server_default=sa.text('0.0')),
        sa.Column('roi_pct', sa.Float(), nullable=False, server_default=sa.text('0.0')),
        sa.Column('avg_clv_proxy_pct', sa.Float(), nullable=False, server_default=sa.text('0.0')),
        sa.Column(
            'report_payload',
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.PrimaryKeyConstraint('id'),
    )

    op.execute('CREATE INDEX ix_evaluation_reports_created_at ON evaluation_reports (created_at DESC)')
    op.execute(
        'CREATE INDEX ix_evaluation_reports_type_created '
        'ON evaluation_reports (report_type, created_at DESC)'
    )


def downgrade() -> None:
    op.execute('DROP INDEX IF EXISTS ix_evaluation_reports_type_created')
    op.execute('DROP INDEX IF EXISTS ix_evaluation_reports_created_at')
    op.drop_table('evaluation_reports')
