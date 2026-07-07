from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from .calendar import CalendarItem
from .common import CompetitionCode


class TournamentStandingTeam(BaseModel):
    model_config = ConfigDict(extra='forbid')
    position: int = Field(ge=0)
    team: str
    crest: str | None = None
    played: int = Field(ge=0)
    won: int = Field(ge=0)
    drawn: int = Field(ge=0)
    lost: int = Field(ge=0)
    goals_for: int
    goals_against: int
    goal_difference: int
    points: int


class TournamentStandingGroup(BaseModel):
    model_config = ConfigDict(extra='forbid')
    group: str
    teams: list[TournamentStandingTeam] = Field(default_factory=list)


class TournamentOverviewResponse(BaseModel):
    model_config = ConfigDict(extra='forbid')
    competition: CompetitionCode
    competition_name: str
    season: int
    generated_at: datetime
    standings_source: str
    groups: list[TournamentStandingGroup] = Field(default_factory=list)
    matches: list[CalendarItem] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


__all__ = [
    'TournamentOverviewResponse',
    'TournamentStandingGroup',
    'TournamentStandingTeam',
]
