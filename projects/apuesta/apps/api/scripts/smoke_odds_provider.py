from __future__ import annotations

import argparse
import re
import unicodedata
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import aliased

from app.database import SessionLocal
from app.dependencies import get_ingest_service
from app.models import Competition, Match, Team
from app.providers.odds_api_io_provider import OddsApiEvent


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Smoke odds-api.io for a concrete upcoming match and bookmaker.")
    parser.add_argument("--competition", required=True, help="Competition code, e.g. PD or EPL.")
    parser.add_argument("--home", required=True, help="Official home team name from DB.")
    parser.add_argument("--away", required=True, help="Official away team name from DB.")
    parser.add_argument("--bookmakers", default="stake,betfair", help="CSV bookmakers to test.")
    parser.add_argument("--days", type=int, default=2, help="Upcoming search horizon in days.")
    return parser.parse_args()


def _split_csv(value: str) -> list[str]:
    return [item.strip().lower() for item in value.split(",") if item.strip()]


def _normalize_name(value: str) -> str:
    clean = unicodedata.normalize("NFKD", value)
    clean = "".join(ch for ch in clean if not unicodedata.combining(ch))
    clean = clean.lower()
    clean = re.sub(r"[^a-z0-9]+", " ", clean)
    return re.sub(r"\s+", " ", clean).strip()


def _find_db_match(*, competition_code: str, home: str, away: str, days: int) -> tuple[Match, Team, Team] | None:
    now = datetime.now(timezone.utc)
    home_team = aliased(Team)
    away_team = aliased(Team)
    with SessionLocal() as db:
        rows = db.execute(
            select(Match, home_team, away_team)
            .join(Competition, Competition.id == Match.competition_id)
            .join(home_team, Match.home_team_id == home_team.id)
            .join(away_team, Match.away_team_id == away_team.id)
            .where(
                Competition.code == competition_code,
                Match.kickoff_utc >= now,
                Match.kickoff_utc <= now + timedelta(days=max(1, days)),
            )
            .order_by(Match.kickoff_utc.asc())
        ).all()
        home_norm = _normalize_name(home)
        away_norm = _normalize_name(away)
        for match, ht, at in rows:
            if _normalize_name(ht.official_name) == home_norm and _normalize_name(at.official_name) == away_norm:
                return match, ht, at
    return None


def _find_provider_event(events: list[OddsApiEvent], *, home: str, away: str, kickoff_utc: datetime) -> OddsApiEvent | None:
    home_norm = _normalize_name(home)
    away_norm = _normalize_name(away)
    candidates: list[OddsApiEvent] = []
    for event in events:
        if _normalize_name(event.home_team_name) == home_norm and _normalize_name(event.away_team_name) == away_norm:
            candidates.append(event)
    if not candidates:
        return None
    return min(
        candidates,
        key=lambda item: abs((item.kickoff_utc.astimezone(timezone.utc) - kickoff_utc.astimezone(timezone.utc)).total_seconds()),
    )


def main() -> int:
    args = _parse_args()
    match_result = _find_db_match(
        competition_code=args.competition.strip().upper(),
        home=args.home,
        away=args.away,
        days=args.days,
    )
    if match_result is None:
        print("match_not_found")
        return 1

    match, home_team, away_team = match_result
    svc = get_ingest_service()
    provider = svc._odds_provider
    events = provider.fetch_events(
        sport="football",
        date_from=datetime.now(timezone.utc),
        date_to=datetime.now(timezone.utc) + timedelta(days=max(1, args.days)),
        limit=1000,
    )
    event = _find_provider_event(
        events,
        home=home_team.official_name,
        away=away_team.official_name,
        kickoff_utc=match.kickoff_utc,
    )
    if event is None:
        print("provider_event_not_found")
        return 1

    print({
        "match_id": match.id,
        "event_id": event.event_id,
        "home": home_team.official_name,
        "away": away_team.official_name,
        "kickoff_utc": match.kickoff_utc.isoformat(),
    })
    for bookmaker in _split_csv(args.bookmakers):
        lines = provider.fetch_all_odds_for_event(
            event.event_id,
            bookmaker=bookmaker,
            requested_market_keys={"MATCH_RESULT", "BTTS", "OU_2_5"},
        )
        print({"bookmaker": bookmaker, "lines": len(lines)})
        for line in lines[:20]:
            print(" ", line.market_key, line.selection, line.line, line.odds_decimal)
    warnings = provider.consume_warnings()
    if warnings:
        print({"warnings": warnings})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
