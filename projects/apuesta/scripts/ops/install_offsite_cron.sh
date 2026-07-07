#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
Usage:
  scripts/ops/install_offsite_cron.sh [--schedule "30 */6 * * *"] [--keep 60] [--source-dir ./backups] [--env-file ./.env]

Description:
  Installs or updates a single cron entry that pushes encrypted backups to offsite storage.

Defaults:
  schedule   -> 30 */6 * * *
  keep       -> 60
  source-dir -> <repo>/backups
  env-file   -> <repo>/.env
EOF
}

schedule='30 */6 * * *'
keep='60'
repo_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
source_dir="${repo_dir}/backups"
env_file="${repo_dir}/.env"
marker='apuesta-backup-offsite'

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
    --source-dir)
      source_dir="${2:-}"
      shift 2
      ;;
    --env-file)
      env_file="${2:-}"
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

log_dir="${repo_dir}/backups"
mkdir -p "$log_dir"

job_cmd="cd ${repo_dir} && ${repo_dir}/scripts/ops/run_offsite_backup.sh --source-dir ${source_dir} --keep ${keep} --env-file ${env_file} >> ${log_dir}/offsite.log 2>&1 # ${marker}"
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
echo "[cron] source_dir=${source_dir}"
echo "[cron] env_file=${env_file}"
echo "[cron] log=${log_dir}/offsite.log"

