"""add user_bets table for P&L tracking

Revision ID: 0005_user_bets
Revises: 0004_sportmonks_staging
Create Date: 2026-03-09 18:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '0005_user_bets'
down_revision: Union[str, Sequence[str], None] = '0004_sportmonks_staging'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'user_bets',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('confirmation_id', sa.Text(), nullable=False),
        sa.Column('match_id', sa.Integer(), nullable=False),
        sa.Column('home_team', sa.Text(), nullable=False),
        sa.Column('away_team', sa.Text(), nullable=False),
        sa.Column('kickoff_utc', sa.DateTime(timezone=True), nullable=False),
        sa.Column('market', sa.Text(), nullable=False),
        sa.Column('selection', sa.Text(), nullable=False),
        sa.Column('odds', sa.Float(), nullable=False),
        sa.Column('fair_odds', sa.Float(), nullable=False),
        sa.Column('ev_pct', sa.Float(), nullable=False),
        sa.Column('edge_pct', sa.Float(), nullable=False),
        sa.Column('confidence', sa.Text(), nullable=False),
        sa.Column('stake', sa.Float(), nullable=False),
        sa.Column('confirmed_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('settled', sa.Boolean(), nullable=False, server_default=sa.text('false')),
        sa.Column('won', sa.Boolean(), nullable=True),
        sa.Column('home_goals', sa.Integer(), nullable=True),
        sa.Column('away_goals', sa.Integer(), nullable=True),
        sa.Column('settled_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('profit', sa.Float(), nullable=True),
        sa.Column('skip_reason', sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(['match_id'], ['matches.id'], ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id'),
    )

    op.execute('CREATE INDEX ix_user_bets_confirmed_at ON user_bets (confirmed_at DESC)')
    op.execute('CREATE INDEX ix_user_bets_match_id ON user_bets (match_id)')
    op.execute('CREATE INDEX ix_user_bets_settled ON user_bets (settled)')


def downgrade() -> None:
    op.execute('DROP INDEX IF EXISTS ix_user_bets_settled')
    op.execute('DROP INDEX IF EXISTS ix_user_bets_match_id')
    op.execute('DROP INDEX IF EXISTS ix_user_bets_confirmed_at')
    op.drop_table('user_bets')
