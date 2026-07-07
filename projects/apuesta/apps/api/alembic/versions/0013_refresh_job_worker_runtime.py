"""add refresh job worker runtime columns

Revision ID: 0013_refresh_job_worker_runtime
Revises: 0012_admin_obs_indexes
Create Date: 2026-03-16 11:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0013_refresh_job_worker_runtime'
down_revision: Union[str, Sequence[str], None] = '0012_admin_obs_indexes'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('refresh_jobs', sa.Column('worker_id', sa.Text(), nullable=True))
    op.add_column('refresh_jobs', sa.Column('heartbeat_at', sa.DateTime(timezone=True), nullable=True))
    op.execute('CREATE INDEX IF NOT EXISTS ix_refresh_jobs_heartbeat_at ON refresh_jobs (heartbeat_at DESC)')


def downgrade() -> None:
    op.execute('DROP INDEX IF EXISTS ix_refresh_jobs_heartbeat_at')
    op.drop_column('refresh_jobs', 'heartbeat_at')
    op.drop_column('refresh_jobs', 'worker_id')
