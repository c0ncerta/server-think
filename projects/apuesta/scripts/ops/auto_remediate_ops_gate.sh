#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
Usage:
  scripts/ops/auto_remediate_ops_gate.sh [--base-url http://localhost:8000] [--env-file /path/.env] [--season 2025] [--competitions PD,CL,EL] [--markets OU_1_5,OU_2_5,OU_3_5,MATCH_RESULT,BTTS] [--trigger-on FAIL|WARN_OR_FAIL] [--refresh-matches true|false] [--refresh-odds true|false] [--refresh-xg true|false] [--persist-diagnostics true|false] [--poll-interval-seconds 3] [--timeout-seconds 900] [--admin-access-token <token>] [--admin-gate-username <user>] [--admin-gate-password <password>] [--dry-run]

Description:
  Checks /api/v1/admin/ops-gate and conditionally launches a refresh job when status is degraded.
  Exit codes:
  - 0 => final status PASS
  - 1 => final status WARN
  - 2 => final status FAIL (or refresh/polling error)
EOF
}

repo_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
base_url="http://localhost:8000"
env_file="${repo_dir}/.env"
season=""
competitions="PD,CL,EL"
markets="OU_1_5,OU_2_5,OU_3_5,MATCH_RESULT,BTTS"
trigger_on="FAIL"
refresh_matches="true"
refresh_odds="true"
refresh_xg="false"
persist_diagnostics="true"
poll_interval_seconds="3"
timeout_seconds="900"
admin_access_token=""
admin_gate_username="${ADMIN_GATE_USERNAME:-}"
admin_gate_password="${ADMIN_GATE_PASSWORD:-}"
dry_run="false"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --base-url)
      base_url="${2:-}"
      shift 2
      ;;
    --env-file)
      env_file="${2:-}"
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
    --markets)
      markets="${2:-}"
      shift 2
      ;;
    --trigger-on)
      trigger_on="${2:-}"
      shift 2
      ;;
    --refresh-matches)
      refresh_matches="${2:-}"
      shift 2
      ;;
    --refresh-odds)
      refresh_odds="${2:-}"
      shift 2
      ;;
    --refresh-xg)
      refresh_xg="${2:-}"
      shift 2
      ;;
    --persist-diagnostics)
      persist_diagnostics="${2:-}"
      shift 2
      ;;
    --poll-interval-seconds)
      poll_interval_seconds="${2:-}"
      shift 2
      ;;
    --timeout-seconds)
      timeout_seconds="${2:-}"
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
    --dry-run)
      dry_run="true"
      shift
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

if [[ -n "$env_file" && -f "$env_file" ]]; then
  set -a
  # shellcheck source=/dev/null
  source "$env_file"
  set +a
fi

if [[ -z "$admin_access_token" && -n "${ADMIN_ACCESS_TOKEN:-}" ]]; then
  admin_access_token="${ADMIN_ACCESS_TOKEN}"
fi

if [[ -z "$season" ]]; then
  month="$(date +%m)"
  year="$(date +%Y)"
  if [[ "$month" -ge 7 ]]; then
    season="$year"
  else
    season="$((year - 1))"
  fi
fi

if [[ "$trigger_on" != "FAIL" && "$trigger_on" != "WARN_OR_FAIL" ]]; then
  echo "--trigger-on must be FAIL or WARN_OR_FAIL" >&2
  exit 1
fi

if ! [[ "$poll_interval_seconds" =~ ^[0-9]+$ ]] || [[ "$poll_interval_seconds" -lt 1 ]]; then
  echo "--poll-interval-seconds must be an integer >= 1" >&2
  exit 1
fi
if ! [[ "$timeout_seconds" =~ ^[0-9]+$ ]] || [[ "$timeout_seconds" -lt 10 ]]; then
  echo "--timeout-seconds must be an integer >= 10" >&2
  exit 1
fi

status_to_code() {
  case "$1" in
    PASS) echo "0" ;;
    WARN) echo "1" ;;
    *) echo "2" ;;
  esac
}

api_request() {
  local method="$1"
  local url="$2"
  local body="${3:-}"
  local response http_code payload
  local curl_args=(-sS -X "$method" "$url" -w $'\n%{http_code}')
  if [[ -n "$admin_gate_username" && -n "$admin_gate_password" ]]; then
    curl_args+=(-u "${admin_gate_username}:${admin_gate_password}")
  fi
  if [[ -n "$admin_access_token" ]]; then
    curl_args+=(-H "Authorization: Bearer ${admin_access_token}")
  fi
  if [[ -n "$body" ]]; then
    curl_args+=(-H "Content-Type: application/json" -d "$body")
  fi

  response="$(curl "${curl_args[@]}")"
  http_code="${response##*$'\n'}"
  payload="${response%$'\n'*}"

  if ! [[ "$http_code" =~ ^[0-9]{3}$ ]]; then
    echo "[ops-remediate] invalid HTTP code: ${http_code}" >&2
    return 1
  fi
  if [[ "$http_code" -lt 200 || "$http_code" -ge 300 ]]; then
    echo "[ops-remediate] request failed method=${method} url=${url} http=${http_code}" >&2
    if [[ -n "$payload" ]]; then
      echo "[ops-remediate] body=${payload}" >&2
    fi
    return 1
  fi

  printf '%s' "$payload"
}

parse_status() {
  python3 - "$1" <<'PY'
import json
import sys
data = json.loads(sys.argv[1])
print(str(data.get("overall_status", "FAIL")).upper())
PY
}

parse_reasons() {
  python3 - "$1" <<'PY'
import json
import sys
data = json.loads(sys.argv[1])
reasons = data.get("reasons") or []
print(" | ".join(str(item) for item in reasons))
PY
}

parse_job_id() {
  python3 - "$1" <<'PY'
import json
import sys
data = json.loads(sys.argv[1])
print(int(data["job_id"]))
PY
}

parse_job_status() {
  python3 - "$1" <<'PY'
import json
import sys
data = json.loads(sys.argv[1])
print(str(data.get("status", "failed")).lower())
PY
}

parse_job_error() {
  python3 - "$1" <<'PY'
import json
import sys
data = json.loads(sys.argv[1])
print(str(data.get("error") or ""))
PY
}

build_refresh_payload() {
  python3 - "$season" "$competitions" "$markets" "$refresh_matches" "$refresh_odds" "$refresh_xg" "$persist_diagnostics" <<'PY'
import json
import sys

def to_bool(raw: str) -> bool:
    value = raw.strip().lower()
    return value in {"1", "true", "yes", "y", "on"}

season = int(sys.argv[1])
competitions = [token.strip().upper() for token in sys.argv[2].split(",") if token.strip()]
markets = [token.strip().upper() for token in sys.argv[3].split(",") if token.strip()]
payload = {
    "competitions": competitions,
    "season": season,
    "markets": markets,
    "refresh_matches": to_bool(sys.argv[4]),
    "refresh_odds": to_bool(sys.argv[5]),
    "refresh_xg": to_bool(sys.argv[6]),
    "persist_diagnostics": to_bool(sys.argv[7]),
}
print(json.dumps(payload, separators=(",", ":")))
PY
}

ops_gate_url="${base_url%/}/api/v1/admin/ops-gate?season=${season}&odds_lookback_hours=48&upcoming_window_days=7&drift_window_hours=168"
IFS=',' read -r -a competition_tokens <<< "$competitions"
for token in "${competition_tokens[@]}"; do
  code="$(echo "$token" | tr '[:lower:]' '[:upper:]' | xargs)"
  if [[ -n "$code" ]]; then
    ops_gate_url="${ops_gate_url}&competitions=${code}"
  fi
done

initial_payload="$(api_request GET "$ops_gate_url")"
initial_status="$(parse_status "$initial_payload")"
initial_reasons="$(parse_reasons "$initial_payload")"
initial_code="$(status_to_code "$initial_status")"

echo "[ops-remediate] initial_status=${initial_status}"
if [[ -n "$initial_reasons" ]]; then
  echo "[ops-remediate] initial_reasons=${initial_reasons}"
fi

should_remediate="false"
case "$initial_status" in
  PASS)
    should_remediate="false"
    ;;
  WARN)
    if [[ "$trigger_on" == "WARN_OR_FAIL" ]]; then
      should_remediate="true"
    fi
    ;;
  FAIL)
    should_remediate="true"
    ;;
  *)
    should_remediate="true"
    ;;
esac

if [[ "$should_remediate" != "true" ]]; then
  echo "[ops-remediate] no action required for trigger_on=${trigger_on}"
  exit "$initial_code"
fi

refresh_payload="$(build_refresh_payload)"
echo "[ops-remediate] remediation_triggered trigger_on=${trigger_on}"
echo "[ops-remediate] refresh_payload=${refresh_payload}"

if [[ "$dry_run" == "true" ]]; then
  echo "[ops-remediate] dry_run=true (refresh not executed)"
  exit "$initial_code"
fi

create_url="${base_url%/}/api/v1/admin/refresh-jobs"
create_payload="$(api_request POST "$create_url" "$refresh_payload")"
job_id="$(parse_job_id "$create_payload")"
echo "[ops-remediate] refresh_job_id=${job_id}"

started_at_epoch="$(date +%s)"
terminal_status=""
while true; do
  now_epoch="$(date +%s)"
  elapsed="$((now_epoch - started_at_epoch))"
  if [[ "$elapsed" -ge "$timeout_seconds" ]]; then
    echo "[ops-remediate] timeout waiting for refresh job id=${job_id} elapsed=${elapsed}s" >&2
    exit 2
  fi

  job_payload="$(api_request GET "${base_url%/}/api/v1/admin/refresh-jobs/${job_id}")"
  job_status="$(parse_job_status "$job_payload")"
  echo "[ops-remediate] refresh_job_status=${job_status} elapsed=${elapsed}s"

  case "$job_status" in
    queued|running)
      sleep "$poll_interval_seconds"
      ;;
    succeeded|partial)
      terminal_status="$job_status"
      break
      ;;
    failed)
      job_error="$(parse_job_error "$job_payload")"
      echo "[ops-remediate] refresh_job_failed id=${job_id} error=${job_error}" >&2
      exit 2
      ;;
    *)
      echo "[ops-remediate] unexpected refresh job status=${job_status}" >&2
      exit 2
      ;;
  esac
done

echo "[ops-remediate] refresh_job_terminal_status=${terminal_status}"

final_payload="$(api_request GET "$ops_gate_url")"
final_status="$(parse_status "$final_payload")"
final_reasons="$(parse_reasons "$final_payload")"
final_code="$(status_to_code "$final_status")"

echo "[ops-remediate] final_status=${final_status}"
if [[ -n "$final_reasons" ]]; then
  echo "[ops-remediate] final_reasons=${final_reasons}"
fi

exit "$final_code"
