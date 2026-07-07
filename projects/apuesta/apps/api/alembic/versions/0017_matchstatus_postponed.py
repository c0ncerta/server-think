"""add postponed match status

Revision ID: 0017_matchstatus_postponed
Revises: 0016_seed_bankroll
Create Date: 2026-03-19 15:55:00.000000
"""

from __future__ import annotations

from alembic import op


revision = '0017_matchstatus_postponed'
down_revision = '0016_seed_bankroll'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TYPE matchstatus ADD VALUE IF NOT EXISTS 'POSTPONED'")


def downgrade() -> None:
    # PostgreSQL enums cannot drop individual values safely in-place.
    pass
