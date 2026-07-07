"""initial schema for real data ingestion

Revision ID: 0001_initial
Revises:
Create Date: 2026-03-01 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '0001_initial'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


match_status_enum = sa.Enum('SCHEDULED', 'FINISHED', name='matchstatus')
selection_snapshot_enum = sa.Enum('OVER', 'UNDER', 'HOME', 'DRAW', 'AWAY', 'YES', 'NO', name='selectiontype')
selection_manual_enum = sa.Enum('OVER', 'UNDER', 'HOME', 'DRAW', 'AWAY', 'YES', 'NO', name='selectionmanualtype')


def upgrade() -> None:
    op.create_table(
        'teams',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('official_name', sa.Text(), nullable=False),
        sa.Column('aliases', postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column('crest_url', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('official_name'),
    )

    op.create_table(
        'competitions',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('code', sa.Text(), nullable=False),
        sa.Column('name', sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('code'),
    )

    op.create_table(
        'seasons',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('competition_id', sa.Integer(), nullable=False),
        sa.Column('year_start', sa.Integer(), nullable=False),
        sa.Column('year_end', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['competition_id'], ['competitions.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('competition_id', 'year_start', name='uq_season_comp_year_start'),
    )

    op.create_table(
        'matches',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('external_id', sa.Text(), nullable=False),
        sa.Column('competition_id', sa.Integer(), nullable=False),
        sa.Column('season_id', sa.Integer(), nullable=False),
        sa.Column('kickoff_utc', sa.DateTime(timezone=True), nullable=False),
        sa.Column('status', match_status_enum, nullable=False),
        sa.Column('matchday', sa.Integer(), nullable=True),
        sa.Column('home_team_id', sa.Integer(), nullable=False),
        sa.Column('away_team_id', sa.Integer(), nullable=False),
        sa.Column('home_goals', sa.Integer(), nullable=True),
        sa.Column('away_goals', sa.Integer(), nullable=True),
        sa.Column('home_xg', sa.Float(), nullable=True),
        sa.Column('away_xg', sa.Float(), nullable=True),
        sa.Column('source', sa.Text(), nullable=False),
        sa.Column('last_synced_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.ForeignKeyConstraint(['competition_id'], ['competitions.id'], ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['season_id'], ['seasons.id'], ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['home_team_id'], ['teams.id'], ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['away_team_id'], ['teams.id'], ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('external_id'),
        sa.UniqueConstraint('home_team_id', 'away_team_id', 'kickoff_utc', name='uq_match_home_away_kickoff'),
    )
    op.create_index('ix_matches_comp_kickoff', 'matches', ['competition_id', 'kickoff_utc'])

    op.create_table(
        'odds_snapshots',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('match_id', sa.Integer(), nullable=False),
        sa.Column('bookmaker', sa.Text(), nullable=False),
        sa.Column('market_key', sa.Text(), nullable=False),
        sa.Column('selection', selection_snapshot_enum, nullable=False),
        sa.Column('line', sa.Float(), nullable=False),
        sa.Column('odds_decimal', sa.Float(), nullable=False),
        sa.Column('captured_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('source', sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(['match_id'], ['matches.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.execute(
        'CREATE INDEX ix_odds_snapshots_lookup '
        'ON odds_snapshots (match_id, bookmaker, market_key, selection, line, captured_at DESC)'
    )

    op.create_table(
        'odds_manual',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('match_id', sa.Integer(), nullable=False),
        sa.Column('bookmaker', sa.Text(), nullable=False),
        sa.Column('market_key', sa.Text(), nullable=False),
        sa.Column('selection', selection_manual_enum, nullable=False),
        sa.Column('line', sa.Float(), nullable=False),
        sa.Column('odds_decimal', sa.Float(), nullable=False),
        sa.Column('entered_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.Column('note', sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(['match_id'], ['matches.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.execute(
        'CREATE INDEX ix_odds_manual_lookup '
        'ON odds_manual (match_id, bookmaker, market_key, selection, line, entered_at DESC)'
    )

    op.create_table(
        'bankroll',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('currency', sa.Text(), nullable=False),
        sa.Column('units', sa.Float(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )

    op.create_table(
        'team_map',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('source', sa.Text(), nullable=False),
        sa.Column('source_name', sa.Text(), nullable=False),
        sa.Column('team_id', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['team_id'], ['teams.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('source', 'source_name', name='uq_team_map_source_name'),
    )


def downgrade() -> None:
    op.drop_table('team_map')
    op.drop_table('bankroll')

    op.execute('DROP INDEX IF EXISTS ix_odds_manual_lookup')
    op.drop_table('odds_manual')

    op.execute('DROP INDEX IF EXISTS ix_odds_snapshots_lookup')
    op.drop_table('odds_snapshots')

    op.drop_index('ix_matches_comp_kickoff', table_name='matches')
    op.drop_table('matches')

    op.drop_table('seasons')
    op.drop_table('competitions')
    op.drop_table('teams')

    selection_manual_enum.drop(op.get_bind(), checkfirst=True)
    selection_snapshot_enum.drop(op.get_bind(), checkfirst=True)
    match_status_enum.drop(op.get_bind(), checkfirst=True)
