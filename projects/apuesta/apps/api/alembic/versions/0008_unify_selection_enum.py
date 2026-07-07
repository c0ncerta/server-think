"""unify selection enum: odds_manual uses selectiontype instead of selectionmanualtype

Revision ID: 0008_unify_selection_enum
Revises: 0007_integrity_constraints
Create Date: 2026-03-11 20:10:00.000000

"""
from typing import Sequence, Union

from alembic import op

revision: str = '0008_unify_selection_enum'
down_revision: Union[str, Sequence[str], None] = '0007_integrity_constraints'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("""
        ALTER TABLE odds_manual
        ALTER COLUMN selection TYPE selectiontype
        USING selection::text::selectiontype
    """)
    op.execute('DROP TYPE IF EXISTS selectionmanualtype')


def downgrade() -> None:
    op.execute("CREATE TYPE selectionmanualtype AS ENUM ('OVER','UNDER','HOME','DRAW','AWAY','YES','NO')")
    op.execute("""
        ALTER TABLE odds_manual
        ALTER COLUMN selection TYPE selectionmanualtype
        USING selection::text::selectionmanualtype
    """)
