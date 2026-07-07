#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
Usage:
  scripts/ops/install_ops_guard_cron.sh [--schedule "15 */2 * * *"] [--trigger-on FAIL|WARN_OR_FAIL] [--env-file /path/.env] [--timeout-seconds 900] [--poll-interval-seconds 3]

Description:
  Installs or updates a single cron entry that runs ops-gate auto-remediation.

Defaults:
  schedule              -> 15 */2 * * *
  trigger-on            -> FAIL
  env-file              -> <repo>/.env
  timeout-seconds       -> 900
  poll-interval-seconds -> 3
EOF
}

schedule='15 */2 * * *'
trigger_on='FAIL'
timeout_seconds='900'
poll_interval_seconds='3'
repo_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
env_file="${repo_dir}/.env"
marker='apuesta-ops-guard'

while [[ $# -gt 0 ]]; do
  case "$1" in
    --schedule)
      schedule="${2:-}"
      shift 2
      ;;
    --trigger-on)
      trigger_on="${2:-}"
      shift 2
      ;;
    --env-file)
      env_file="${2:-}"
      shift 2
      ;;
    --timeout-seconds)
      timeout_seconds="${2:-}"
      shift 2
      ;;
    --poll-interval-seconds)
      poll_interval_seconds="${2:-}"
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

if [[ "$trigger_on" != 'FAIL' && "$trigger_on" != 'WARN_OR_FAIL' ]]; then
  echo "--trigger-on must be FAIL or WARN_OR_FAIL" >&2
  exit 1
fi
if ! [[ "$timeout_seconds" =~ ^[0-9]+$ ]] || [[ "$timeout_seconds" -lt 10 ]]; then
  echo "--timeout-seconds must be an integer >= 10" >&2
  exit 1
fi
if ! [[ "$poll_interval_seconds" =~ ^[0-9]+$ ]] || [[ "$poll_interval_seconds" -lt 1 ]]; then
  echo "--poll-interval-seconds must be an integer >= 1" >&2
  exit 1
fi

log_dir="${repo_dir}/backups"
mkdir -p "$log_dir"

job_cmd="cd ${repo_dir} && ${repo_dir}/scripts/ops/auto_remediate_ops_gate.sh --base-url http://localhost:8000 --trigger-on ${trigger_on} --env-file ${env_file} --timeout-seconds ${timeout_seconds} --poll-interval-seconds ${poll_interval_seconds} >> ${log_dir}/ops-guard.log 2>&1 # ${marker}"
job_line="${schedule} ${job_cmd}"

current_file="$(mktemp)"
new_file="$(mktemp)"
trap 'rm -f "$current_file" "$new_file"' EXIT

if crontab -l >"$current_file" 2>/dev/null; then
  true
else
  : >"$current_file"
fi

grep -v "${marker}" "$current_file" >"$new_file" || true
printf '%s\n' "$job_line" >>"$new_file"
crontab "$new_file"

echo "[cron] installed marker=${marker}"
echo "[cron] schedule=${schedule}"
echo "[cron] trigger_on=${trigger_on}"
echo "[cron] env_file=${env_file}"
echo "[cron] timeout_seconds=${timeout_seconds}"
echo "[cron] poll_interval_seconds=${poll_interval_seconds}"
echo "[cron] log=${log_dir}/ops-guard.log"

