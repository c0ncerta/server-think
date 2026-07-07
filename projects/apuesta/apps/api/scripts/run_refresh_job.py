from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from typing import Any

import httpx
import jwt

from app.core.settings import get_settings


def _build_admin_token(secret: str) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": "ops-script",
        "type": "admin_access",
        "role": "admin",
        "email": "ops-script@apuesta.local",
        "iss": "apuesta-web",
        "iat": int(now.timestamp()),
        "exp": int((now.timestamp()) + 600),
    }
    return jwt.encode(payload, secret, algorithm="HS256")


def _parse_args() -> argparse.Namespace:
    settings = get_settings()
    default_competitions = settings.scheduler_competitions_list
    default_season = settings.refresh_season(competitions=default_competitions)
    parser = argparse.ArgumentParser(description="Enqueue an official admin refresh-job and wait for completion.")
    parser.add_argument("--api-base-url", default="http://api:8000", help="Base URL for the API container.")
    parser.add_argument("--competitions", default=",".join(default_competitions), help="CSV competition codes.")
    parser.add_argument("--markets", default="OU_0_5,OU_1_5,OU_2_5,OU_3_5,OU_4_5,MATCH_RESULT,BTTS", help="CSV markets.")
    parser.add_argument("--season", type=int, default=default_season)
    parser.add_argument("--refresh-matches", action="store_true", default=False)
    parser.add_argument("--refresh-xg", action="store_true", default=False)
    parser.add_argument("--refresh-odds", action="store_true", default=True)
    parser.add_argument("--poll-seconds", type=float, default=2.0)
    parser.add_argument("--timeout-seconds", type=float, default=180.0)
    return parser.parse_args()


def _split_csv(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


def main() -> int:
    args = _parse_args()
    settings = get_settings()
    if not settings.ADMIN_AUTH_TOKEN_SECRET:
        print("ADMIN_AUTH_TOKEN_SECRET is required.", file=sys.stderr)
        return 2

    token = _build_admin_token(settings.ADMIN_AUTH_TOKEN_SECRET)
    payload = {
        "competitions": _split_csv(args.competitions),
        "season": args.season,
        "markets": _split_csv(args.markets),
        "refresh_matches": bool(args.refresh_matches),
        "refresh_xg": bool(args.refresh_xg),
        "refresh_odds": bool(args.refresh_odds),
        "persist_diagnostics": True,
    }

    headers = {"Authorization": f"Bearer {token}"}
    base_url = args.api_base_url.rstrip("/")
    with httpx.Client(timeout=30.0) as client:
        create = client.post(f"{base_url}/api/v1/admin/refresh-jobs", json=payload, headers=headers)
        create.raise_for_status()
        created = create.json()
        job_id = int(created["job_id"])
        print(json.dumps({"job_id": job_id, "created_at": created.get("created_at"), "status": created.get("status")}, indent=2))

        deadline = time.monotonic() + max(1.0, args.timeout_seconds)
        while time.monotonic() < deadline:
            time.sleep(max(0.2, args.poll_seconds))
            current = client.get(f"{base_url}/api/v1/admin/refresh-jobs/{job_id}", headers=headers)
            current.raise_for_status()
            body: dict[str, Any] = current.json()
            status = str(body.get("status") or "")
            print(json.dumps({"job_id": job_id, "status": status, "finished_at": body.get("finished_at")}, indent=2))
            if status in {"succeeded", "partial", "failed"}:
                print(json.dumps(body, indent=2))
                return 0 if status in {"succeeded", "partial"} else 1

    print(json.dumps({"job_id": job_id, "status": "timeout"}, indent=2), file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
