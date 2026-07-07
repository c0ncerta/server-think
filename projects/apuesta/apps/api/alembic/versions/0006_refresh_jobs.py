"""add refresh_jobs table for async refresh orchestration

Revision ID: 0006_refresh_jobs
Revises: 0005_user_bets
Create Date: 2026-03-11 10:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '0006_refresh_jobs'
down_revision: Union[str, Sequence[str], None] = '0005_user_bets'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'refresh_jobs',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('status', sa.Text(), nullable=False, server_default=sa.text("'queued'")),
        sa.Column('request_payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column('response_payload', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('error_message', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.Column('started_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint('id'),
    )

    op.execute('CREATE INDEX ix_refresh_jobs_created_at ON refresh_jobs (created_at DESC)')
    op.execute('CREATE INDEX ix_refresh_jobs_status_created ON refresh_jobs (status, created_at DESC)')


def downgrade() -> None:
    op.execute('DROP INDEX IF EXISTS ix_refresh_jobs_status_created')
    op.execute('DROP INDEX IF EXISTS ix_refresh_jobs_created_at')
    op.drop_table('refresh_jobs')
