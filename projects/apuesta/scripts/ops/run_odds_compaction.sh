#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
Usage:
  scripts/ops/run_odds_compaction.sh [--env-file /path/.env] [--retention-days 21] [--keep-per-key 2] [--dry-run]

Description:
  Runs odds snapshots compaction inside the API container.
  Intended for cron-safe usage.

Defaults:
  env-file       -> <repo>/.env
  retention-days -> value from env or 21
  keep-per-key   -> value from env or 2
EOF
}

repo_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
env_file="${repo_dir}/.env"
retention_days=""
keep_per_key=""
dry_run="false"

while [[ $# -gt 0 ]]; do
  case "$1" in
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

if [[ -f "$env_file" ]]; then
  set -a
  # shellcheck source=/dev/null
  source "$env_file"
  set +a
fi

resolved_retention="${retention_days:-${ODDS_SNAPSHOTS_COMPACTION_RETENTION_DAYS:-21}}"
resolved_keep="${keep_per_key:-${ODDS_SNAPSHOTS_COMPACTION_KEEP_PER_KEY:-2}}"

if ! [[ "$resolved_retention" =~ ^[0-9]+$ ]] || [[ "$resolved_retention" -lt 1 ]]; then
  echo "retention-days must be an integer >= 1" >&2
  exit 1
fi
if ! [[ "$resolved_keep" =~ ^[0-9]+$ ]] || [[ "$resolved_keep" -lt 1 ]]; then
  echo "keep-per-key must be an integer >= 1" >&2
  exit 1
fi

cmd=(
  docker compose
  --project-directory "$repo_dir"
  exec -T api
  python scripts/compact_odds_snapshots.py
  --retention-days "$resolved_retention"
  --keep-per-key "$resolved_keep"
)
if [[ "$dry_run" == "true" ]]; then
  cmd+=(--dry-run)
fi

"${cmd[@]}"
