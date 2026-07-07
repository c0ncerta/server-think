from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import httpx
from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session, aliased

from app.core.settings import get_settings
from app.database import get_db
from app.dependencies import get_football_provider
from app.models import Competition, Match, Team
from app.models import MatchStatus as MatchStatusModel
from app.providers.football_data_provider import FootballDataProvider
from app.schemas import CalendarItem, CompetitionCode
from app.schemas.tournaments import (
    TournamentOverviewResponse,
    TournamentStandingGroup,
    TournamentStandingTeam,
)

router = APIRouter(prefix='/api/v1/tournaments', tags=['tournaments'])


@dataclass
class _TableRow:
    team: str
    crest: str | None
    played: int = 0
    won: int = 0
    drawn: int = 0
    lost: int = 0
    goals_for: int = 0
    goals_against: int = 0
    points: int = 0

    @property
    def goal_difference(self) -> int:
        return self.goals_for - self.goals_against


@router.get('/overview', response_model=TournamentOverviewResponse)
def get_tournament_overview(
    competition: CompetitionCode,
    season: int | None = Query(default=None, ge=2000, le=2100),
    db: Session = Depends(get_db),
    football_provider: FootballDataProvider = Depends(get_football_provider),
) -> TournamentOverviewResponse:
    settings = get_settings()
    resolved_season = season or settings.refresh_season(competitions=[competition.value])
    competition_row = db.scalar(select(Competition).where(Competition.code == competition.value).limit(1))
    competition_name = competition_row.name if competition_row is not None else competition.value
    warnings: list[str] = []

    groups, standings_source = _fetch_provider_standings(
        football_provider=football_provider,
        competition=competition,
        season=resolved_season,
        warnings=warnings,
    )
    if _looks_like_flat_group_stage(groups):
        groups = _split_flat_group_stage(
            groups=groups,
            football_provider=football_provider,
            competition=competition,
            season=resolved_season,
            warnings=warnings,
        )
    matches = _load_tournament_matches(db, competition=competition)
    if not groups:
        groups = _build_db_standings(matches)
        standings_source = 'computed'

    return TournamentOverviewResponse(
        competition=competition,
        competition_name=competition_name,
        season=resolved_season,
        generated_at=datetime.now(timezone.utc),
        standings_source=standings_source,
        groups=groups,
        matches=matches,
        warnings=warnings,
    )


def _fetch_provider_standings(
    *,
    football_provider: FootballDataProvider,
    competition: CompetitionCode,
    season: int,
    warnings: list[str],
) -> tuple[list[TournamentStandingGroup], str]:
    try:
        provider_groups = football_provider.fetch_standings(competition.value, season)
    except (RuntimeError, httpx.HTTPError, ValueError) as exc:
        warnings.append(f'football-data standings unavailable: {exc.__class__.__name__}')
        return [], 'computed'

    groups = [
        TournamentStandingGroup(
            group=group.group,
            teams=[
                TournamentStandingTeam(
                    position=team.position,
                    team=team.team_name,
                    crest=team.team_crest_url,
                    played=team.played,
                    won=team.won,
                    drawn=team.drawn,
                    lost=team.lost,
                    goals_for=team.goals_for,
                    goals_against=team.goals_against,
                    goal_difference=team.goal_difference,
                    points=team.points,
                )
                for team in group.teams
            ],
        )
        for group in provider_groups
    ]
    return groups, 'football-data.org'


def _looks_like_flat_group_stage(groups: list[TournamentStandingGroup]) -> bool:
    if len(groups) != 1:
        return False
    group = groups[0]
    return group.group.casefold() in {'group stage', 'general'} and len(group.teams) > 8


def _split_flat_group_stage(
    *,
    groups: list[TournamentStandingGroup],
    football_provider: FootballDataProvider,
    competition: CompetitionCode,
    season: int,
    warnings: list[str],
) -> list[TournamentStandingGroup]:
    if not groups:
        return groups
    try:
        provider_matches = football_provider.fetch_matches(competition.value, season)
    except (RuntimeError, httpx.HTTPError, ValueError) as exc:
        warnings.append(f'football-data match groups unavailable: {exc.__class__.__name__}')
        return groups

    group_by_team: dict[str, str] = {}
    group_order: list[str] = []
    for match in provider_matches:
        if not match.group_name:
            continue
        if match.group_name not in group_order:
            group_order.append(match.group_name)
        group_by_team.setdefault(match.home_team_name, match.group_name)
        group_by_team.setdefault(match.away_team_name, match.group_name)

    if not group_by_team:
        return groups

    teams_by_group: dict[str, list[TournamentStandingTeam]] = {group: [] for group in group_order}
    ungrouped: list[TournamentStandingTeam] = []
    for team in groups[0].teams:
        group_name = group_by_team.get(team.team)
        if group_name is None:
            ungrouped.append(team)
            continue
        teams_by_group.setdefault(group_name, []).append(team)

    split_groups: list[TournamentStandingGroup] = []
    for group_name in sorted(group_order):
        teams = teams_by_group.get(group_name, [])
        if not teams:
            continue
        ordered = _sort_group_teams(teams)
        split_groups.append(
            TournamentStandingGroup(
                group=group_name,
                teams=[
                    team.model_copy(update={'position': index})
                    for index, team in enumerate(ordered, start=1)
                ],
            )
        )
    if ungrouped:
        split_groups.append(
            TournamentStandingGroup(
                group='Sin grupo',
                teams=[
                    team.model_copy(update={'position': index})
                    for index, team in enumerate(_sort_group_teams(ungrouped), start=1)
                ],
            )
        )
    return split_groups or groups


def _sort_group_teams(teams: list[TournamentStandingTeam]) -> list[TournamentStandingTeam]:
    return sorted(
        teams,
        key=lambda team: (-team.points, -team.goal_difference, -team.goals_for, team.team.casefold()),
    )


def _load_tournament_matches(db: Session, *, competition: CompetitionCode) -> list[CalendarItem]:
    now_utc = datetime.now(timezone.utc)
    range_from = now_utc - timedelta(days=45)
    range_to = now_utc + timedelta(days=75)
    home_team = aliased(Team)
    away_team = aliased(Team)

    rows = db.execute(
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
    ).all()

    return [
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


def _build_db_standings(matches: list[CalendarItem]) -> list[TournamentStandingGroup]:
    rows: dict[str, _TableRow] = {}
    for match in matches:
        if match.status != 'FINISHED' or match.home_goals is None or match.away_goals is None:
            continue
        home = rows.setdefault(match.home_team, _TableRow(team=match.home_team, crest=match.home_crest))
        away = rows.setdefault(match.away_team, _TableRow(team=match.away_team, crest=match.away_crest))
        _apply_result(home, goals_for=match.home_goals, goals_against=match.away_goals)
        _apply_result(away, goals_for=match.away_goals, goals_against=match.home_goals)

    ordered = sorted(
        rows.values(),
        key=lambda row: (-row.points, -row.goal_difference, -row.goals_for, row.team.casefold()),
    )
    teams = [
        TournamentStandingTeam(
            position=index,
            team=row.team,
            crest=row.crest,
            played=row.played,
            won=row.won,
            drawn=row.drawn,
            lost=row.lost,
            goals_for=row.goals_for,
            goals_against=row.goals_against,
            goal_difference=row.goal_difference,
            points=row.points,
        )
        for index, row in enumerate(ordered, start=1)
    ]
    return [TournamentStandingGroup(group='General', teams=teams)] if teams else []


def _apply_result(row: _TableRow, *, goals_for: int, goals_against: int) -> None:
    row.played += 1
    row.goals_for += goals_for
    row.goals_against += goals_against
    if goals_for > goals_against:
        row.won += 1
        row.points += 3
    elif goals_for == goals_against:
        row.drawn += 1
        row.points += 1
    else:
        row.lost += 1
