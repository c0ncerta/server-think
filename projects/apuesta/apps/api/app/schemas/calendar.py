from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict

from .common import CompetitionCode, MatchStatusOut


class CalendarItem(BaseModel):
    model_config = ConfigDict(extra='forbid')
    match_id: int
    external_id: str
    competition: CompetitionCode
    competition_name: str
    kickoff_utc: datetime
    status: MatchStatusOut
    matchday: int | None
    home_team: str
    away_team: str
    home_goals: int | None
    away_goals: int | None
    home_crest: str | None = None
    away_crest: str | None = None


class CalendarResponse(BaseModel):
    model_config = ConfigDict(extra='forbid')
    items: list[CalendarItem]


class H2HItem(BaseModel):
    model_config = ConfigDict(extra='forbid')
    match_id: int
    kickoff_utc: datetime
    competition: CompetitionCode
    competition_name: str
    home_team: str
    away_team: str
    home_goals: int | None
    away_goals: int | None
    home_crest: str | None = None
    away_crest: str | None = None


class H2HResponse(BaseModel):
    model_config = ConfigDict(extra='forbid')
    items: list[H2HItem]


__all__ = ['CalendarItem', 'CalendarResponse', 'H2HItem', 'H2HResponse']
