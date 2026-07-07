from __future__ import annotations

from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Enum, Float, ForeignKey, Index, Integer, Text, UniqueConstraint, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base, Selection


class OddsSnapshot(Base):
    __tablename__ = 'odds_snapshots'
    __table_args__ = (
        Index(
            'ix_odds_snapshots_lookup',
            'match_id',
            'bookmaker',
            'market_key',
            'selection',
            'line',
            text('captured_at DESC'),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    match_id: Mapped[int] = mapped_column(ForeignKey('matches.id', ondelete='CASCADE'), nullable=False)
    bookmaker: Mapped[str] = mapped_column(Text, nullable=False)
    market_key: Mapped[str] = mapped_column(Text, nullable=False)
    selection: Mapped[Selection] = mapped_column(
        Enum(Selection, name='selectiontype', native_enum=True, create_constraint=False),
        nullable=False,
    )
    line: Mapped[float] = mapped_column(Float, nullable=False)
    odds_decimal: Mapped[float] = mapped_column(Float, nullable=False)
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    source: Mapped[str] = mapped_column(Text, nullable=False)

    match: Mapped['Match'] = relationship('Match', back_populates='odds_snapshots')


class OddsManual(Base):
    __tablename__ = 'odds_manual'
    __table_args__ = (
        UniqueConstraint(
            'match_id', 'bookmaker', 'market_key', 'selection', 'line',
            name='uq_odds_manual_match_book_market_sel_line',
        ),
        Index(
            'ix_odds_manual_lookup',
            'match_id',
            'bookmaker',
            'market_key',
            'selection',
            'line',
            text('entered_at DESC'),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    match_id: Mapped[int] = mapped_column(ForeignKey('matches.id', ondelete='CASCADE'), nullable=False)
    bookmaker: Mapped[str] = mapped_column(Text, nullable=False)
    market_key: Mapped[str] = mapped_column(Text, nullable=False)
    selection: Mapped[Selection] = mapped_column(
        Enum(Selection, name='selectiontype', native_enum=True, create_constraint=False),
        nullable=False,
    )
    line: Mapped[float] = mapped_column(Float, nullable=False)
    odds_decimal: Mapped[float] = mapped_column(Float, nullable=False)
    entered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    note: Mapped[str | None] = mapped_column(Text, nullable=True)

    match: Mapped['Match'] = relationship('Match', back_populates='odds_manual')


class Bankroll(Base):
    __tablename__ = 'bankroll'
    __table_args__ = (
        CheckConstraint('id = 1', name='ck_bankroll_singleton'),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    currency: Mapped[str] = mapped_column(Text, nullable=False)
    units: Mapped[float] = mapped_column(Float, nullable=False)


__all__ = ['Bankroll', 'OddsManual', 'OddsSnapshot']
