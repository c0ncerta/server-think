"""security events observability

Revision ID: 0015_security_events
Revises: 0014_user_bets_ou_markets
Create Date: 2026-03-17 16:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0015_security_events'
down_revision: Union[str, Sequence[str], None] = '0014_user_bets_ou_markets'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'security_events',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('site_key', sa.Text(), nullable=False, server_default=sa.text("'apuesta'")),
        sa.Column('source', sa.Text(), nullable=False, server_default=sa.text("'api'")),
        sa.Column('event', sa.Text(), nullable=False),
        sa.Column('outcome', sa.Text(), nullable=False),
        sa.Column('method', sa.Text(), nullable=True),
        sa.Column('path', sa.Text(), nullable=True),
        sa.Column('client_ip', sa.Text(), nullable=True),
        sa.Column('user_agent', sa.Text(), nullable=True),
        sa.Column('email', sa.Text(), nullable=True),
        sa.Column('status_code', sa.Integer(), nullable=True),
        sa.Column('perimeter_gate', sa.Boolean(), nullable=False, server_default=sa.text('false')),
        sa.Column('meta', sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column('occurred_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_security_events_site_occurred', 'security_events', ['site_key', 'occurred_at'], unique=False)
    op.create_index('ix_security_events_event_occurred', 'security_events', ['event', 'occurred_at'], unique=False)
    op.create_index('ix_security_events_client_ip_occurred', 'security_events', ['client_ip', 'occurred_at'], unique=False)
    op.create_index('ix_security_events_path_occurred', 'security_events', ['path', 'occurred_at'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_security_events_path_occurred', table_name='security_events')
    op.drop_index('ix_security_events_client_ip_occurred', table_name='security_events')
    op.drop_index('ix_security_events_event_occurred', table_name='security_events')
    op.drop_index('ix_security_events_site_occurred', table_name='security_events')
    op.drop_table('security_events')
