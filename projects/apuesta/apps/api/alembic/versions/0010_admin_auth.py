"""admin auth: allowlist and login codes

Revision ID: 0010_admin_auth
Revises: 0009_cleanup_constraints
Create Date: 2026-03-13 18:20:00.000000

"""
from typing import Sequence, Union

from alembic import op

revision: str = '0010_admin_auth'
down_revision: Union[str, Sequence[str], None] = '0009_cleanup_constraints'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE admin_allowlist (
            id SERIAL PRIMARY KEY,
            email TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'admin',
            active BOOLEAN NOT NULL DEFAULT true,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_admin_allowlist_email UNIQUE (email)
        )
        """
    )
    op.execute(
        """
        CREATE INDEX ix_admin_allowlist_active_email
        ON admin_allowlist (active, email)
        """
    )

    op.execute(
        """
        CREATE TABLE admin_login_codes (
            id SERIAL PRIMARY KEY,
            email TEXT NOT NULL,
            code_hash TEXT NOT NULL,
            expires_at TIMESTAMPTZ NOT NULL,
            consumed_at TIMESTAMPTZ NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )
    op.execute(
        """
        CREATE INDEX ix_admin_login_codes_email_created
        ON admin_login_codes (email, created_at DESC)
        """
    )
    op.execute(
        """
        CREATE INDEX ix_admin_login_codes_expires_at
        ON admin_login_codes (expires_at)
        """
    )


def downgrade() -> None:
    op.execute('DROP INDEX IF EXISTS ix_admin_login_codes_expires_at')
    op.execute('DROP INDEX IF EXISTS ix_admin_login_codes_email_created')
    op.execute('DROP TABLE IF EXISTS admin_login_codes')
    op.execute('DROP INDEX IF EXISTS ix_admin_allowlist_active_email')
    op.execute('DROP TABLE IF EXISTS admin_allowlist')
