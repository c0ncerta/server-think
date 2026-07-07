"""expand user_bets market constraint for extended OU lines

Revision ID: 0014_user_bets_ou_markets
Revises: 0013_refresh_job_worker_runtime
Create Date: 2026-03-16 23:55:00.000000

"""
from typing import Sequence, Union

from alembic import op


revision: str = '0014_user_bets_ou_markets'
down_revision: Union[str, Sequence[str], None] = '0013_refresh_job_worker_runtime'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute('ALTER TABLE user_bets DROP CONSTRAINT IF EXISTS ck_user_bets_market')
    op.execute("""
        ALTER TABLE user_bets
        ADD CONSTRAINT ck_user_bets_market
        CHECK (market IN ('OU_0_5','OU_1_5','OU_2_5','OU_3_5','OU_4_5','MATCH_RESULT','BTTS'))
    """)


def downgrade() -> None:
    op.execute('ALTER TABLE user_bets DROP CONSTRAINT IF EXISTS ck_user_bets_market')
    op.execute("""
        ALTER TABLE user_bets
        ADD CONSTRAINT ck_user_bets_market
        CHECK (market IN ('OU_1_5','OU_2_5','OU_3_5','MATCH_RESULT','BTTS'))
    """)
