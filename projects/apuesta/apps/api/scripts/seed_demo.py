from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import text

from app.database import SessionLocal
from app.models import (
    Bankroll,
    Competition,
    Match,
    MatchStatus,
    OddsManual,
    OddsSnapshot,
    Season,
    Selection,
    Team,
    TeamMap,
)


def seed() -> None:
    now = datetime.now(timezone.utc)

    with SessionLocal() as db:
        db.execute(text(
            'TRUNCATE '
            'user_bets, evaluation_reports, ingest_diagnostics_runs, '
            'sportmonks_metric_snapshots, sportmonks_fixture_raw, refresh_jobs, '
            'odds_snapshots, odds_manual, team_map, matches, seasons, '
            'competitions, teams, bankroll '
            'CASCADE'
        ))
        db.commit()

        competitions = [
            Competition(code='WC', name='FIFA World Cup'),
            Competition(code='PD', name='LaLiga'),
            Competition(code='CL', name='UEFA Champions League'),
            Competition(code='EPL', name='Premier League'),
        ]
        db.add_all(competitions)
        db.flush()

        comp_map = {item.code: item.id for item in competitions}

        seasons = [
            Season(competition_id=comp_map['WC'], year_start=2026, year_end=2026),
            Season(competition_id=comp_map['PD'], year_start=2025, year_end=2026),
            Season(competition_id=comp_map['CL'], year_start=2025, year_end=2026),
            Season(competition_id=comp_map['EPL'], year_start=2025, year_end=2026),
        ]
        db.add_all(seasons)
        db.flush()
        season_map = {s.competition_id: s.id for s in seasons}

        teams = [
            Team(official_name='Real Madrid', aliases=['RMA']),
            Team(official_name='FC Barcelona', aliases=['BAR']),
            Team(official_name='Atletico Madrid', aliases=['ATM']),
            Team(official_name='Sevilla FC', aliases=['SEV']),
        ]
        db.add_all(teams)
        db.flush()
        team_map = {team.official_name: team.id for team in teams}

        mappings = [
            TeamMap(source='football-data', source_name='Real Madrid CF', team_id=team_map['Real Madrid']),
            TeamMap(source='football-data', source_name='FC Barcelona', team_id=team_map['FC Barcelona']),
            TeamMap(source='football-data', source_name='Club Atletico de Madrid', team_id=team_map['Atletico Madrid']),
            TeamMap(source='football-data', source_name='Sevilla FC', team_id=team_map['Sevilla FC']),
            TeamMap(source='odds-api', source_name='Real Madrid', team_id=team_map['Real Madrid']),
            TeamMap(source='odds-api', source_name='Barcelona', team_id=team_map['FC Barcelona']),
            TeamMap(source='odds-api', source_name='Atletico Madrid', team_id=team_map['Atletico Madrid']),
            TeamMap(source='odds-api', source_name='Sevilla', team_id=team_map['Sevilla FC']),
        ]
        db.add_all(mappings)

        past_matches = [
            Match(
                external_id='fd_1001',
                competition_id=comp_map['PD'],
                season_id=season_map[comp_map['PD']],
                kickoff_utc=now - timedelta(days=24),
                status=MatchStatus.FINISHED,
                matchday=9,
                home_team_id=team_map['Real Madrid'],
                away_team_id=team_map['Sevilla FC'],
                home_goals=2,
                away_goals=1,
                home_xg=2.1,
                away_xg=0.9,
                source='football-data.org',
                last_synced_at=now,
            ),
            Match(
                external_id='fd_1002',
                competition_id=comp_map['PD'],
                season_id=season_map[comp_map['PD']],
                kickoff_utc=now - timedelta(days=20),
                status=MatchStatus.FINISHED,
                matchday=10,
                home_team_id=team_map['FC Barcelona'],
                away_team_id=team_map['Atletico Madrid'],
                home_goals=1,
                away_goals=1,
                home_xg=1.6,
                away_xg=1.2,
                source='football-data.org',
                last_synced_at=now,
            ),
            Match(
                external_id='fd_1003',
                competition_id=comp_map['PD'],
                season_id=season_map[comp_map['PD']],
                kickoff_utc=now - timedelta(days=16),
                status=MatchStatus.FINISHED,
                matchday=11,
                home_team_id=team_map['Atletico Madrid'],
                away_team_id=team_map['Sevilla FC'],
                home_goals=2,
                away_goals=0,
                home_xg=1.8,
                away_xg=0.8,
                source='football-data.org',
                last_synced_at=now,
            ),
        ]

        upcoming_matches = [
            Match(
                external_id='fd_2001',
                competition_id=comp_map['PD'],
                season_id=season_map[comp_map['PD']],
                kickoff_utc=now + timedelta(days=2),
                status=MatchStatus.SCHEDULED,
                matchday=28,
                home_team_id=team_map['Real Madrid'],
                away_team_id=team_map['FC Barcelona'],
                source='football-data.org',
                last_synced_at=now,
            ),
            Match(
                external_id='fd_2002',
                competition_id=comp_map['PD'],
                season_id=season_map[comp_map['PD']],
                kickoff_utc=now + timedelta(days=3),
                status=MatchStatus.SCHEDULED,
                matchday=28,
                home_team_id=team_map['Atletico Madrid'],
                away_team_id=team_map['Sevilla FC'],
                source='football-data.org',
                last_synced_at=now,
            ),
        ]

        db.add_all(past_matches + upcoming_matches)
        db.flush()

        m1, m2 = upcoming_matches

        db.add_all(
            [
                OddsSnapshot(
                    match_id=m1.id,
                    bookmaker='stake',
                    market_key='OU_2_5',
                    selection=Selection.OVER,
                    line=2.5,
                    odds_decimal=2.06,
                    captured_at=now - timedelta(minutes=35),
                    source='odds-api.io',
                ),
                OddsSnapshot(
                    match_id=m1.id,
                    bookmaker='stake',
                    market_key='OU_2_5',
                    selection=Selection.UNDER,
                    line=2.5,
                    odds_decimal=1.82,
                    captured_at=now - timedelta(minutes=35),
                    source='odds-api.io',
                ),
                OddsSnapshot(
                    match_id=m2.id,
                    bookmaker='stake',
                    market_key='OU_2_5',
                    selection=Selection.OVER,
                    line=2.5,
                    odds_decimal=1.95,
                    captured_at=now - timedelta(minutes=20),
                    source='odds-api.io',
                ),
                OddsSnapshot(
                    match_id=m2.id,
                    bookmaker='stake',
                    market_key='OU_2_5',
                    selection=Selection.UNDER,
                    line=2.5,
                    odds_decimal=1.92,
                    captured_at=now - timedelta(minutes=20),
                    source='odds-api.io',
                ),
            ]
        )

        db.add_all(
            [
                OddsManual(
                    match_id=m1.id,
                    bookmaker='winamax_es',
                    market_key='OU_2_5',
                    selection=Selection.OVER,
                    line=2.5,
                    odds_decimal=2.12,
                    entered_at=now - timedelta(minutes=10),
                    note='seed dev',
                ),
                OddsManual(
                    match_id=m1.id,
                    bookmaker='winamax_es',
                    market_key='OU_2_5',
                    selection=Selection.UNDER,
                    line=2.5,
                    odds_decimal=1.78,
                    entered_at=now - timedelta(minutes=10),
                    note='seed dev',
                ),
            ]
        )

        db.add(Bankroll(id=1, currency='EUR', units=1000.0))
        db.commit()


if __name__ == '__main__':
    seed()
    print('Seed completed (development only).')
