"""cleanup: Team.aliases JSONB array check

Revision ID: 0009_cleanup_constraints
Revises: 0008_unify_selection_enum
Create Date: 2026-03-11 20:30:00.000000

"""
from typing import Sequence, Union

from alembic import op

revision: str = '0009_cleanup_constraints'
down_revision: Union[str, Sequence[str], None] = '0008_unify_selection_enum'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("""
        ALTER TABLE teams
        ADD CONSTRAINT ck_teams_aliases_is_array
        CHECK (jsonb_typeof(aliases) = 'array')
    """)


def downgrade() -> None:
    op.execute('ALTER TABLE teams DROP CONSTRAINT IF EXISTS ck_teams_aliases_is_array')
