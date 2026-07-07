"""seed bankroll singleton with default units

Revision ID: 0016_seed_bankroll
Revises: 0015_security_events
Create Date: 2026-03-18 17:25:00.000000

"""
from typing import Sequence, Union

from alembic import op


revision: str = '0016_seed_bankroll'
down_revision: Union[str, Sequence[str], None] = '0015_security_events'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("""
        INSERT INTO bankroll (id, currency, units)
        VALUES (1, 'EUR', 100.0)
        ON CONFLICT (id) DO NOTHING
    """)


def downgrade() -> None:
    op.execute("""
        DELETE FROM bankroll
        WHERE id = 1
          AND currency = 'EUR'
          AND units = 100.0
    """)
