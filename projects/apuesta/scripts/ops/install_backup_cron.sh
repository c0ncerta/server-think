#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
Usage:
  scripts/ops/install_backup_cron.sh [--schedule "0 */6 * * *"] [--keep 28] [--service postgres]

Description:
  Installs or updates a single cron entry that runs the Postgres backup rotation script.

Defaults:
  schedule -> 0 */6 * * *
  keep     -> 28
  service  -> postgres
EOF
}

schedule='0 */6 * * *'
keep='28'
service='postgres'
marker='apuesta-backup-rotate'

while [[ $# -gt 0 ]]; do
  case "$1" in
    --schedule)
      schedule="${2:-}"
      shift 2
      ;;
    --keep)
      keep="${2:-}"
      shift 2
      ;;
    --service)
      service="${2:-}"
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

if ! [[ "$keep" =~ ^[0-9]+$ ]] || [[ "$keep" -lt 1 ]]; then
  echo "--keep must be an integer >= 1" >&2
  exit 1
fi

repo_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
log_dir="${repo_dir}/backups"
mkdir -p "$log_dir"

job_cmd="cd ${repo_dir} && ${repo_dir}/scripts/ops/backup_postgres_rotate.sh --dir ${repo_dir}/backups --keep ${keep} --service ${service} >> ${log_dir}/backup.log 2>&1 # ${marker}"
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
echo "[cron] keep=${keep}"
echo "[cron] service=${service}"
echo "[cron] log=${log_dir}/backup.log"
