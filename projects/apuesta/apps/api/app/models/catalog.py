from __future__ import annotations

from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Enum, Float, ForeignKey, Index, Integer, Text, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base, MatchStatus


class Team(Base):
    __tablename__ = 'teams'
    __table_args__ = (
        CheckConstraint("jsonb_typeof(aliases) = 'array'", name='ck_teams_aliases_is_array'),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    official_name: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    aliases: Mapped[list[str]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        server_default=text("'[]'::jsonb"),
    )
    crest_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class Competition(Base):
    __tablename__ = 'competitions'

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)


class Season(Base):
    __tablename__ = 'seasons'
    __table_args__ = (UniqueConstraint('competition_id', 'year_start', name='uq_season_comp_year_start'),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    competition_id: Mapped[int] = mapped_column(ForeignKey('competitions.id', ondelete='CASCADE'), nullable=False)
    year_start: Mapped[int] = mapped_column(Integer, nullable=False)
    year_end: Mapped[int] = mapped_column(Integer, nullable=False)


class Match(Base):
    __tablename__ = 'matches'
    __table_args__ = (
        Index('ix_matches_comp_kickoff', 'competition_id', 'kickoff_utc'),
        UniqueConstraint('home_team_id', 'away_team_id', 'kickoff_utc', name='uq_match_home_away_kickoff'),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    external_id: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    competition_id: Mapped[int] = mapped_column(ForeignKey('competitions.id', ondelete='RESTRICT'), nullable=False)
    season_id: Mapped[int] = mapped_column(ForeignKey('seasons.id', ondelete='RESTRICT'), nullable=False)
    kickoff_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[MatchStatus] = mapped_column(Enum(MatchStatus, name='matchstatus', native_enum=True), nullable=False)
    matchday: Mapped[int | None] = mapped_column(Integer, nullable=True)
    home_team_id: Mapped[int] = mapped_column(ForeignKey('teams.id', ondelete='RESTRICT'), nullable=False)
    away_team_id: Mapped[int] = mapped_column(ForeignKey('teams.id', ondelete='RESTRICT'), nullable=False)
    home_goals: Mapped[int | None] = mapped_column(Integer, nullable=True)
    away_goals: Mapped[int | None] = mapped_column(Integer, nullable=True)
    home_xg: Mapped[float | None] = mapped_column(Float, nullable=True)
    away_xg: Mapped[float | None] = mapped_column(Float, nullable=True)
    source: Mapped[str] = mapped_column(Text, nullable=False)
    last_synced_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

    competition: Mapped[Competition] = relationship('Competition')
    season: Mapped[Season] = relationship('Season')
    home_team: Mapped[Team] = relationship('Team', foreign_keys=[home_team_id])
    away_team: Mapped[Team] = relationship('Team', foreign_keys=[away_team_id])
    odds_snapshots: Mapped[list['OddsSnapshot']] = relationship('OddsSnapshot', back_populates='match')
    odds_manual: Mapped[list['OddsManual']] = relationship('OddsManual', back_populates='match')
    bets: Mapped[list['UserBet']] = relationship('UserBet', back_populates='match')


class TeamMap(Base):
    __tablename__ = 'team_map'
    __table_args__ = (UniqueConstraint('source', 'source_name', name='uq_team_map_source_name'),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source: Mapped[str] = mapped_column(Text, nullable=False)
    source_name: Mapped[str] = mapped_column(Text, nullable=False)
    team_id: Mapped[int] = mapped_column(ForeignKey('teams.id', ondelete='CASCADE'), nullable=False)

    team: Mapped[Team] = relationship('Team')


__all__ = ['Competition', 'Match', 'Season', 'Team', 'TeamMap']
