from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone

from sqlalchemy import text

from app.database import SessionLocal


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Report odds snapshot coverage by match and bookmaker from the live DB.")
    parser.add_argument("--competitions", default="PD,EPL", help="CSV competition codes.")
    parser.add_argument("--days", type=int, default=2, help="Upcoming horizon in days.")
    return parser.parse_args()


def _split_csv(value: str) -> list[str]:
    return [item.strip().upper() for item in value.split(",") if item.strip()]


def main() -> int:
    args = _parse_args()
    competitions = _split_csv(args.competitions)
    now = datetime.now(timezone.utc)
    horizon = now + timedelta(days=max(1, args.days))
    sql = text(
        """
        SELECT
          c.code,
          m.kickoff_utc,
          ht.official_name AS home,
          at.official_name AS away,
          os.bookmaker,
          count(*) AS snapshots,
          max(os.captured_at) AS last_snapshot
        FROM odds_snapshots os
        JOIN matches m ON m.id = os.match_id
        JOIN competitions c ON c.id = m.competition_id
        JOIN teams ht ON ht.id = m.home_team_id
        JOIN teams at ON at.id = m.away_team_id
        WHERE c.code = ANY(:competitions)
          AND m.kickoff_utc >= :range_from
          AND m.kickoff_utc <= :range_to
        GROUP BY 1,2,3,4,5
        ORDER BY m.kickoff_utc, home, away, os.bookmaker
        """
    )

    with SessionLocal() as db:
        rows = db.execute(
            sql,
            {"competitions": competitions, "range_from": now, "range_to": horizon},
        ).fetchall()

    print(f"rows: {len(rows)}")
    for row in rows:
        print(row)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
