#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
Usage:
  scripts/ops/run_offsite_backup.sh [--env-file /path/.env] [--source-dir ./backups] [--dest-dir /offsite/path] [--keep 60] [--file /path/backup.sql.gz]

Description:
  Loads backup-related env vars from an env file and executes encrypted offsite push.
  Intended for cron-safe usage (single command, no inline secrets in crontab).

Defaults:
  env-file   -> <repo>/.env
  source-dir -> <repo>/backups
  keep       -> 60
EOF
}

repo_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
env_file="${repo_dir}/.env"
source_dir="${repo_dir}/backups"
dest_dir=""
keep="60"
input_file=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --env-file)
      env_file="${2:-}"
      shift 2
      ;;
    --source-dir)
      source_dir="${2:-}"
      shift 2
      ;;
    --dest-dir)
      dest_dir="${2:-}"
      shift 2
      ;;
    --keep)
      keep="${2:-}"
      shift 2
      ;;
    --file)
      input_file="${2:-}"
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

read_env_value() {
  local file_path="$1"
  local key="$2"
  python3 - "$file_path" "$key" <<'PY'
import pathlib
import sys

env_path = pathlib.Path(sys.argv[1])
key = sys.argv[2]
if not env_path.exists():
    raise SystemExit(1)

for raw_line in env_path.read_text().splitlines():
    line = raw_line.strip()
    if not line or line.startswith("#") or "=" not in line:
        continue
    name, value = line.split("=", 1)
    if name.strip() != key:
        continue
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
        value = value[1:-1]
    print(value)
    raise SystemExit(0)

raise SystemExit(1)
PY
}

if [[ -n "$env_file" ]]; then
  if [[ ! -f "$env_file" ]]; then
    echo "Env file not found: $env_file" >&2
    exit 1
  fi
  if [[ -z "$dest_dir" ]]; then
    dest_dir="$(read_env_value "$env_file" 'BACKUP_OFFSITE_DIR' 2>/dev/null || true)"
  fi
  export BACKUP_ENCRYPTION_PASSPHRASE
  BACKUP_ENCRYPTION_PASSPHRASE="$(read_env_value "$env_file" 'BACKUP_ENCRYPTION_PASSPHRASE' 2>/dev/null || true)"
fi

cmd=("${repo_dir}/scripts/ops/offsite_push_encrypted.sh" "--source-dir" "$source_dir" "--keep" "$keep")
if [[ -n "$dest_dir" ]]; then
  cmd+=("--dest-dir" "$dest_dir")
fi
if [[ -n "$input_file" ]]; then
  cmd+=("--file" "$input_file")
fi

"${cmd[@]}"
