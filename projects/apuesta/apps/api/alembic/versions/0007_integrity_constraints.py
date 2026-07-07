"""add integrity constraints: unique, check, partial indexes

Revision ID: 0007_integrity_constraints
Revises: 0006_refresh_jobs
Create Date: 2026-03-11 20:00:00.000000

"""
from typing import Sequence, Union

from alembic import op

revision: str = '0007_integrity_constraints'
down_revision: Union[str, Sequence[str], None] = '0006_refresh_jobs'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # -- UserBet: prevent duplicate bets from double-click --
    op.create_unique_constraint(
        'uq_user_bets_confirmation_match_market_selection',
        'user_bets',
        ['confirmation_id', 'match_id', 'market', 'selection'],
    )

    op.execute("""
        ALTER TABLE user_bets
        ADD CONSTRAINT ck_user_bets_market
        CHECK (market IN ('OU_1_5','OU_2_5','OU_3_5','MATCH_RESULT','BTTS'))
    """)

    op.execute("""
        ALTER TABLE user_bets
        ADD CONSTRAINT ck_user_bets_selection
        CHECK (selection IN ('OVER','UNDER','HOME','DRAW','AWAY','YES','NO'))
    """)

    # -- OddsManual: prevent duplicate manual entries for same market --
    op.create_unique_constraint(
        'uq_odds_manual_match_book_market_sel_line',
        'odds_manual',
        ['match_id', 'bookmaker', 'market_key', 'selection', 'line'],
    )

    # -- RefreshJob: enforce valid status values --
    op.execute("""
        ALTER TABLE refresh_jobs
        ADD CONSTRAINT ck_refresh_jobs_status
        CHECK (status IN ('queued','running','succeeded','partial','failed'))
    """)

    # -- SportmonksFixtureRaw: replace broken unique constraint with partial indexes --
    op.drop_constraint(
        'uq_sportmonks_fixture_raw_fixture_hash',
        'sportmonks_fixture_raw',
        type_='unique',
    )
    op.execute("""
        CREATE UNIQUE INDEX uq_sportmonks_fixture_raw_id_hash
        ON sportmonks_fixture_raw (provider_fixture_id, payload_hash)
        WHERE provider_fixture_id IS NOT NULL
    """)
    op.execute("""
        CREATE UNIQUE INDEX uq_sportmonks_fixture_raw_null_hash
        ON sportmonks_fixture_raw (payload_hash)
        WHERE provider_fixture_id IS NULL
    """)

    # -- Bankroll: enforce singleton --
    op.execute("""
        ALTER TABLE bankroll
        ADD CONSTRAINT ck_bankroll_singleton CHECK (id = 1)
    """)


def downgrade() -> None:
    op.execute('ALTER TABLE bankroll DROP CONSTRAINT IF EXISTS ck_bankroll_singleton')
    op.execute('DROP INDEX IF EXISTS uq_sportmonks_fixture_raw_null_hash')
    op.execute('DROP INDEX IF EXISTS uq_sportmonks_fixture_raw_id_hash')
    op.create_unique_constraint(
        'uq_sportmonks_fixture_raw_fixture_hash',
        'sportmonks_fixture_raw',
        ['provider_fixture_id', 'payload_hash'],
    )
    op.execute('ALTER TABLE refresh_jobs DROP CONSTRAINT IF EXISTS ck_refresh_jobs_status')
    op.drop_constraint(
        'uq_odds_manual_match_book_market_sel_line',
        'odds_manual',
        type_='unique',
    )
    op.execute('ALTER TABLE user_bets DROP CONSTRAINT IF EXISTS ck_user_bets_selection')
    op.execute('ALTER TABLE user_bets DROP CONSTRAINT IF EXISTS ck_user_bets_market')
    op.drop_constraint(
        'uq_user_bets_confirmation_match_market_selection',
        'user_bets',
        type_='unique',
    )
