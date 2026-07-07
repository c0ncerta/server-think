#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
Usage:
  scripts/ops/install_security_review_cron.sh [--schedule "0 9 1 * *"] [--public-base-url https://tu-dominio.com] [--api-base-url http://localhost:8000] [--env-file /path/.env] [--require-private-ssh yes|no]

Description:
  Installs or updates a single cron entry that runs the production security
  baseline review and appends its output to backups/security-review.log.

Defaults:
  schedule            -> 0 9 1 * *
  public-base-url     -> http://localhost:3000
  api-base-url        -> http://localhost:8000
  env-file            -> <repo>/.env
  require-private-ssh -> no
EOF
}

schedule='0 9 1 * *'
repo_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
public_base_url='http://localhost:3000'
api_base_url='http://localhost:8000'
env_file="${repo_dir}/.env"
require_private_ssh='no'
marker='apuesta-security-review'

while [[ $# -gt 0 ]]; do
  case "$1" in
    --schedule)
      schedule="${2:-}"
      shift 2
      ;;
    --public-base-url)
      public_base_url="${2:-}"
      shift 2
      ;;
    --api-base-url)
      api_base_url="${2:-}"
      shift 2
      ;;
    --env-file)
      env_file="${2:-}"
      shift 2
      ;;
    --require-private-ssh)
      require_private_ssh="${2:-}"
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

if [[ "$require_private_ssh" != 'yes' && "$require_private_ssh" != 'no' ]]; then
  echo "--require-private-ssh must be yes or no" >&2
  exit 1
fi

log_dir="${repo_dir}/backups"
mkdir -p "$log_dir"

job_cmd="cd ${repo_dir} && ${repo_dir}/scripts/ops/check_security_baseline.sh --public-base-url ${public_base_url} --api-base-url ${api_base_url} --env-file ${env_file} --require-private-ssh ${require_private_ssh} >> ${log_dir}/security-review.log 2>&1 # ${marker}"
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
echo "[cron] public_base_url=${public_base_url}"
echo "[cron] api_base_url=${api_base_url}"
echo "[cron] env_file=${env_file}"
echo "[cron] require_private_ssh=${require_private_ssh}"
echo "[cron] log=${log_dir}/security-review.log"
