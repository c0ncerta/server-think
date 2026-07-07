#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
Usage:
  scripts/ops/check_ops_gate.sh [--base-url http://localhost:8000] [--season 2025] [--competitions PD,CL,EL] [--odds-lookback-hours 48] [--upcoming-window-days 7] [--drift-window-hours 168] [--admin-access-token <token>] [--admin-gate-username <user>] [--admin-gate-password <password>]

Description:
  Calls /api/v1/admin/ops-gate and returns an operational exit code:
  - 0 => PASS
  - 1 => WARN
  - 2 => FAIL

Notes:
  Export ADMIN_ACCESS_TOKEN or pásalo con --admin-access-token para llamar
  a rutas admin protegidas. Si pasas por Caddy en Internet pública, usa también
  ADMIN_GATE_USERNAME / ADMIN_GATE_PASSWORD o los flags equivalentes.
EOF
}

base_url="http://localhost:8000"
season=""
competitions="PD,CL,EL"
odds_lookback_hours="48"
upcoming_window_days="7"
drift_window_hours="168"
admin_access_token="${ADMIN_ACCESS_TOKEN:-}"
admin_gate_username="${ADMIN_GATE_USERNAME:-}"
admin_gate_password="${ADMIN_GATE_PASSWORD:-}"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --base-url)
      base_url="${2:-}"
      shift 2
      ;;
    --season)
      season="${2:-}"
      shift 2
      ;;
    --competitions)
      competitions="${2:-}"
      shift 2
      ;;
    --odds-lookback-hours)
      odds_lookback_hours="${2:-}"
      shift 2
      ;;
    --upcoming-window-days)
      upcoming_window_days="${2:-}"
      shift 2
      ;;
    --drift-window-hours)
      drift_window_hours="${2:-}"
      shift 2
      ;;
    --admin-access-token)
      admin_access_token="${2:-}"
      shift 2
      ;;
    --admin-gate-username)
      admin_gate_username="${2:-}"
      shift 2
      ;;
    --admin-gate-password)
      admin_gate_password="${2:-}"
      shift 2
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown argument: $1" >&2
      usage >&2
      exit 1
      ;;
  esac
done

if [[ -z "$season" ]]; then
  month="$(date +%m)"
  year="$(date +%Y)"
  if [[ "$month" -ge 7 ]]; then
    season="$year"
  else
    season="$((year - 1))"
  fi
fi

endpoint="${base_url%/}/api/v1/admin/ops-gate?season=${season}&odds_lookback_hours=${odds_lookback_hours}&upcoming_window_days=${upcoming_window_days}&drift_window_hours=${drift_window_hours}"
IFS=',' read -r -a competition_tokens <<< "$competitions"
for token in "${competition_tokens[@]}"; do
  code="$(echo "$token" | tr '[:lower:]' '[:upper:]' | xargs)"
  if [[ -n "$code" ]]; then
    endpoint="${endpoint}&competitions=${code}"
  fi
done

curl_args=(-sS "$endpoint")
if [[ -n "$admin_gate_username" && -n "$admin_gate_password" ]]; then
  curl_args=(-sS -u "${admin_gate_username}:${admin_gate_password}" "$endpoint")
fi
if [[ -n "$admin_access_token" ]]; then
  curl_args+=(-H "Authorization: Bearer ${admin_access_token}")
fi

payload="$(curl "${curl_args[@]}")"

python3 - "$payload" <<'PY'
import json
import sys

raw = sys.argv[1] if len(sys.argv) > 1 else ""
if not raw.strip():
    print("[ops-gate] empty response body", file=sys.stderr)
    raise SystemExit(2)

data = json.loads(raw)
status = str(data.get("overall_status", "FAIL")).upper()
reasons = data.get("reasons") or []
checks = data.get("checks") or []

print(f"[ops-gate] overall={status}")
if reasons:
    print(f"[ops-gate] reasons={' | '.join(str(x) for x in reasons)}")
for item in checks:
    key = str(item.get("key", "unknown"))
    check_status = str(item.get("status", "FAIL")).upper()
    summary = str(item.get("summary", ""))
    print(f"[ops-gate] check={key} status={check_status} summary={summary}")

if status == "PASS":
    raise SystemExit(0)
if status == "WARN":
    raise SystemExit(1)
raise SystemExit(2)
PY
