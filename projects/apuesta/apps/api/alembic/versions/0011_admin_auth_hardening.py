"""admin auth hardening

Revision ID: 0011_admin_auth_hardening
Revises: 0010_admin_auth
Create Date: 2026-03-15 21:15:00.000000

"""
from typing import Sequence, Union

from alembic import op

revision: str = '0011_admin_auth_hardening'
down_revision: Union[str, Sequence[str], None] = '0010_admin_auth'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE admin_login_codes
        ADD COLUMN failed_attempts INTEGER NOT NULL DEFAULT 0
        """
    )
    op.execute(
        """
        ALTER TABLE admin_login_codes
        ADD COLUMN invalidated_at TIMESTAMPTZ NULL
        """
    )


def downgrade() -> None:
    op.execute('ALTER TABLE admin_login_codes DROP COLUMN IF EXISTS invalidated_at')
    op.execute('ALTER TABLE admin_login_codes DROP COLUMN IF EXISTS failed_attempts')
