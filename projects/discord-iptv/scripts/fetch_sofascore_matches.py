#!/usr/bin/env python3
import asyncio
import json
import sys
from datetime import datetime, timezone

TARGET_TOURNAMENTS = {
    8: "La Liga",
    7: "Champions League",
}
SPAIN_CODES = {"ES"}


def to_utc_iso(start_timestamp):
    if not start_timestamp:
        return None

    return (
        datetime.fromtimestamp(int(start_timestamp), tz=timezone.utc)
        .isoformat()
        .replace("+00:00", "Z")
    )


def get_status(event):
    status = event.get("status") or {}
    return status.get("type") or status.get("description")


def get_unique_tournament_id(event):
    tournament = event.get("tournament") or {}
    unique_tournament = tournament.get("uniqueTournament") or {}
    return unique_tournament.get("id")


async def collect_match(api, match_cls, event):
    match_id = event.get("id")
    if not match_id:
        return None

    tournament_id = get_unique_tournament_id(event)
    if tournament_id not in TARGET_TOURNAMENTS:
        return None

    match_client = match_cls(api, match_id=match_id)
    channels_payload = await match_client.match_channels()
    country_channels = channels_payload.get("countryChannels") or {}

    channel_ids = []
    for code in SPAIN_CODES:
        for channel_id in country_channels.get(code, []):
            if channel_id not in channel_ids:
                channel_ids.append(channel_id)

    broadcasters = []
    seen_names = set()
    for channel_id in channel_ids:
        channel_name = await match_client.get_channel(channel_id)
        if not channel_name:
            continue

        normalized_name = str(channel_name).strip()
        if not normalized_name or normalized_name.lower() in seen_names:
            continue

        seen_names.add(normalized_name.lower())
        broadcasters.append(
            {
                "name": normalized_name,
                "countryCode": "ES",
                "countryName": "Spain",
            }
        )

    home_team = event.get("homeTeam") or {}
    away_team = event.get("awayTeam") or {}

    return {
        "id": str(match_id),
        "homeTeam": home_team.get("name"),
        "homeTeamId": home_team.get("id"),
        "awayTeam": away_team.get("name"),
        "awayTeamId": away_team.get("id"),
        "utcDate": to_utc_iso(event.get("startTimestamp")),
        "competition": TARGET_TOURNAMENTS[tournament_id],
        "status": get_status(event),
        "broadcasters": broadcasters,
    }


async def main():
    if len(sys.argv) < 2:
        raise SystemExit("Usage: fetch_sofascore_matches.py YYYY-MM-DD")

    target_date = sys.argv[1]

    try:
        from sofascore_wrapper.api import SofascoreAPI
        from sofascore_wrapper.match import Match
    except ImportError as error:
        print(
            "Missing Python dependency. Install with: python3 -m pip install -r scripts/requirements-match-provider.txt",
            file=sys.stderr,
        )
        raise SystemExit(2) from error

    api = SofascoreAPI()

    try:
        listing_client = Match(api)
        listing = await listing_client.games_by_date("football", target_date)
        events = listing.get("events") or []

        matches = []
        for event in events:
            try:
                normalized_match = await collect_match(api, Match, event)
                if normalized_match:
                    matches.append(normalized_match)
            except Exception as error:  # pragma: no cover - defensive runtime guard
                event_id = event.get("id")
                print(
                    f"Skipping event {event_id}: {error}",
                    file=sys.stderr,
                )

        print(
            json.dumps(
                {
                    "provider": "sofascore_wrapper",
                    "date": target_date,
                    "matches": matches,
                },
                ensure_ascii=False,
            )
        )
    finally:
        await api.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except Exception as error:
        message = str(error)
        if "playwright install" in message.lower() or "executable doesn't exist" in message.lower():
            print(
                "Playwright Chromium no está instalado. Ejecuta: bash scripts/setup-match-provider.sh",
                file=sys.stderr,
            )
        else:
            print(f"Error en el proveedor SofaScore: {message}", file=sys.stderr)
        raise SystemExit(1)
