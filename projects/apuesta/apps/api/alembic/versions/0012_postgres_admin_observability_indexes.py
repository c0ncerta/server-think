"""postgres admin observability indexes

Revision ID: 0012_admin_obs_indexes
Revises: 0011_admin_auth_hardening
Create Date: 2026-03-15 23:35:00.000000

"""
from typing import Sequence, Union

from alembic import op

revision: str = '0012_admin_obs_indexes'
down_revision: Union[str, Sequence[str], None] = '0011_admin_auth_hardening'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_evaluation_reports_signature_generated
        ON evaluation_reports (
            report_type,
            window_from,
            window_to,
            entry_hours_before_kickoff,
            generated_at DESC
        )
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_refresh_jobs_active_created
        ON refresh_jobs (created_at DESC)
        WHERE status IN ('queued', 'running')
        """
    )


def downgrade() -> None:
    op.execute('DROP INDEX IF EXISTS ix_refresh_jobs_active_created')
    op.execute('DROP INDEX IF EXISTS ix_evaluation_reports_signature_generated')
