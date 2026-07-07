from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session, aliased

from app.database import get_db
from app.models import Competition, Match, Team
from app.schemas import CalendarItem, CalendarResponse, CompetitionCode, H2HItem, H2HResponse
from app.models import MatchStatus as MatchStatusModel
from app.utils import to_utc

router = APIRouter(prefix='/api/v1', tags=['calendar'])


@router.get('/calendar', response_model=CalendarResponse)
def get_calendar(
    competition: CompetitionCode,
    from_dt: datetime | None = Query(default=None, alias='from'),
    to_dt: datetime | None = Query(default=None, alias='to'),
    db: Session = Depends(get_db),
) -> CalendarResponse:
    now_utc = datetime.now(timezone.utc)
    range_from = to_utc(from_dt) if from_dt else (now_utc - timedelta(days=7))
    range_to = to_utc(to_dt) if to_dt else (now_utc + timedelta(days=30))

    if range_from >= range_to:
        raise HTTPException(status_code=422, detail="'from' must be earlier than 'to'.")

    home_team = aliased(Team)
    away_team = aliased(Team)

    stmt = (
        select(
            Match,
            Competition.code,
            Competition.name,
            home_team.official_name.label('home_name'),
            away_team.official_name.label('away_name'),
            home_team.crest_url.label('home_crest'),
            away_team.crest_url.label('away_crest'),
        )
        .join(Competition, Competition.id == Match.competition_id)
        .join(home_team, Match.home_team_id == home_team.id)
        .join(away_team, Match.away_team_id == away_team.id)
        .where(
            Competition.code == competition.value,
            Match.status != MatchStatusModel.POSTPONED,
            Match.kickoff_utc >= range_from,
            Match.kickoff_utc <= range_to,
        )
        .order_by(Match.kickoff_utc.asc())
    )

    rows = db.execute(stmt).all()
    items = [
        CalendarItem(
            match_id=row.Match.id,
            external_id=row.Match.external_id,
            competition=CompetitionCode(row.code),
            competition_name=row.name,
            kickoff_utc=row.Match.kickoff_utc,
            status=row.Match.status.value,
            matchday=row.Match.matchday,
            home_team=row.home_name,
            away_team=row.away_name,
            home_goals=row.Match.home_goals,
            away_goals=row.Match.away_goals,
            home_crest=row.home_crest,
            away_crest=row.away_crest,
        )
        for row in rows
    ]

    return CalendarResponse(items=items)


@router.get('/matches/{match_id}/h2h', response_model=H2HResponse)
def get_h2h(
    match_id: int,
    limit: int = Query(default=5, ge=1, le=20),
    db: Session = Depends(get_db),
) -> H2HResponse:
    target = db.get(Match, match_id)
    if target is None:
        raise HTTPException(status_code=404, detail='Match not found.')

    home_team = aliased(Team)
    away_team = aliased(Team)

    stmt = (
        select(
            Match,
            Competition.code,
            Competition.name,
            home_team.official_name.label('home_name'),
            away_team.official_name.label('away_name'),
            home_team.crest_url.label('home_crest'),
            away_team.crest_url.label('away_crest'),
        )
        .join(Competition, Competition.id == Match.competition_id)
        .join(home_team, Match.home_team_id == home_team.id)
        .join(away_team, Match.away_team_id == away_team.id)
        .where(
            Match.status == MatchStatusModel.FINISHED,
            Match.id != match_id,
            (
                (Match.home_team_id == target.home_team_id) & (Match.away_team_id == target.away_team_id)
            ) | (
                (Match.home_team_id == target.away_team_id) & (Match.away_team_id == target.home_team_id)
            ),
        )
        .order_by(Match.kickoff_utc.desc())
        .limit(limit)
    )

    rows = db.execute(stmt).all()
    items = [
        H2HItem(
            match_id=row.Match.id,
            kickoff_utc=row.Match.kickoff_utc,
            competition=CompetitionCode(row.code),
            competition_name=row.name,
            home_team=row.home_name,
            away_team=row.away_name,
            home_goals=row.Match.home_goals,
            away_goals=row.Match.away_goals,
            home_crest=row.home_crest,
            away_crest=row.away_crest,
        )
        for row in rows
    ]

    return H2HResponse(items=items)
