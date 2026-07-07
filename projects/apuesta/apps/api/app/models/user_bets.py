from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, Float, ForeignKey, Index, Integer, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base


class UserBet(Base):
    __tablename__ = 'user_bets'
    __table_args__ = (
        UniqueConstraint(
            'confirmation_id', 'match_id', 'market', 'selection',
            name='uq_user_bets_confirmation_match_market_selection',
        ),
        CheckConstraint(
            "market IN ('OU_0_5','OU_1_5','OU_2_5','OU_3_5','OU_4_5','MATCH_RESULT','BTTS')",
            name='ck_user_bets_market',
        ),
        CheckConstraint(
            "selection IN ('OVER','UNDER','HOME','DRAW','AWAY','YES','NO')",
            name='ck_user_bets_selection',
        ),
        Index('ix_user_bets_confirmed_at', text('confirmed_at DESC')),
        Index('ix_user_bets_match_id', 'match_id'),
        Index('ix_user_bets_settled', 'settled'),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    confirmation_id: Mapped[str] = mapped_column(Text, nullable=False)
    match_id: Mapped[int] = mapped_column(ForeignKey('matches.id', ondelete='RESTRICT'), nullable=False)
    home_team: Mapped[str] = mapped_column(Text, nullable=False)
    away_team: Mapped[str] = mapped_column(Text, nullable=False)
    kickoff_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    market: Mapped[str] = mapped_column(Text, nullable=False)
    selection: Mapped[str] = mapped_column(Text, nullable=False)
    odds: Mapped[float] = mapped_column(Float, nullable=False)
    fair_odds: Mapped[float] = mapped_column(Float, nullable=False)
    ev_pct: Mapped[float] = mapped_column(Float, nullable=False)
    edge_pct: Mapped[float] = mapped_column(Float, nullable=False)
    confidence: Mapped[str] = mapped_column(Text, nullable=False)
    stake: Mapped[float] = mapped_column(Float, nullable=False)
    confirmed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    settled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text('false'))
    won: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    home_goals: Mapped[int | None] = mapped_column(Integer, nullable=True)
    away_goals: Mapped[int | None] = mapped_column(Integer, nullable=True)
    settled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    profit: Mapped[float | None] = mapped_column(Float, nullable=True)
    skip_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    match: Mapped['Match'] = relationship('Match', back_populates='bets')


__all__ = ['UserBet']
