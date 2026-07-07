#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
Usage:
  scripts/ops/install_odds_compaction_cron.sh [--schedule "20 3 * * *"] [--env-file /path/.env] [--retention-days 21] [--keep-per-key 2]

Description:
  Installs or updates a single cron entry to compact historical odds snapshots.

Defaults:
  schedule       -> 20 3 * * *
  env-file       -> <repo>/.env
  retention-days -> value from env or 21
  keep-per-key   -> value from env or 2
EOF
}

schedule='20 3 * * *'
repo_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
env_file="${repo_dir}/.env"
retention_days=''
keep_per_key=''
marker='apuesta-odds-compaction'

while [[ $# -gt 0 ]]; do
  case "$1" in
    --schedule)
      schedule="${2:-}"
      shift 2
      ;;
    --env-file)
      env_file="${2:-}"
      shift 2
      ;;
    --retention-days)
      retention_days="${2:-}"
      shift 2
      ;;
    --keep-per-key)
      keep_per_key="${2:-}"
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

if [[ -f "$env_file" ]]; then
  set -a
  # shellcheck source=/dev/null
  source "$env_file"
  set +a
fi

resolved_retention="${retention_days:-${ODDS_SNAPSHOTS_COMPACTION_RETENTION_DAYS:-21}}"
resolved_keep="${keep_per_key:-${ODDS_SNAPSHOTS_COMPACTION_KEEP_PER_KEY:-2}}"

if ! [[ "$resolved_retention" =~ ^[0-9]+$ ]] || [[ "$resolved_retention" -lt 1 ]]; then
  echo "--retention-days must be an integer >= 1" >&2
  exit 1
fi
if ! [[ "$resolved_keep" =~ ^[0-9]+$ ]] || [[ "$resolved_keep" -lt 1 ]]; then
  echo "--keep-per-key must be an integer >= 1" >&2
  exit 1
fi

log_dir="${repo_dir}/backups"
mkdir -p "$log_dir"

job_cmd="cd ${repo_dir} && ${repo_dir}/scripts/ops/run_odds_compaction.sh --env-file ${env_file} --retention-days ${resolved_retention} --keep-per-key ${resolved_keep} >> ${log_dir}/odds-compaction.log 2>&1 # ${marker}"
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
echo "[cron] env_file=${env_file}"
echo "[cron] retention_days=${resolved_retention}"
echo "[cron] keep_per_key=${resolved_keep}"
echo "[cron] log=${log_dir}/odds-compaction.log"
