#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
Usage:
  scripts/ops/check_backup_posture.sh [--dir ./backups] [--env-file ./.env] [--local-max-age-hours 12] [--offsite-max-age-hours 24]

Description:
  Checks the local/offsite backup posture for the Docker Postgres deployment and
  returns an operational exit code:
  - 0 => PASS
  - 1 => WARN
  - 2 => FAIL
EOF
}

repo_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
backup_dir="${repo_dir}/backups"
env_file="${repo_dir}/.env"
local_max_age_hours='12'
offsite_max_age_hours='24'

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dir)
      backup_dir="${2:-}"
      shift 2
      ;;
    --env-file)
      env_file="${2:-}"
      shift 2
      ;;
    --local-max-age-hours)
      local_max_age_hours="${2:-}"
      shift 2
      ;;
    --offsite-max-age-hours)
      offsite_max_age_hours="${2:-}"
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

if ! [[ "$local_max_age_hours" =~ ^[0-9]+$ ]] || [[ "$local_max_age_hours" -lt 1 ]]; then
  echo "--local-max-age-hours must be an integer >= 1" >&2
  exit 1
fi
if ! [[ "$offsite_max_age_hours" =~ ^[0-9]+$ ]] || [[ "$offsite_max_age_hours" -lt 1 ]]; then
  echo "--offsite-max-age-hours must be an integer >= 1" >&2
  exit 1
fi

failures=0
warnings=0

pass() {
  echo "[PASS] $1"
}

warn() {
  warnings=$((warnings + 1))
  echo "[WARN] $1"
}

fail() {
  failures=$((failures + 1))
  echo "[FAIL] $1"
}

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

latest_matching_file() {
  local dir="$1"
  local pattern="$2"
  python3 - "$dir" "$pattern" <<'PY'
import glob
import os
import sys

directory = sys.argv[1]
pattern = sys.argv[2]
matches = [path for path in glob.glob(os.path.join(directory, pattern)) if os.path.isfile(path)]
if not matches:
    raise SystemExit(1)
matches.sort(key=lambda path: os.path.getmtime(path), reverse=True)
print(matches[0])
PY
}

file_age_hours() {
  local file_path="$1"
  python3 - "$file_path" <<'PY'
import os
import sys
import time

path = sys.argv[1]
age_seconds = max(0.0, time.time() - os.path.getmtime(path))
print(f"{age_seconds / 3600.0:.2f}")
PY
}

if [[ ! -d "$backup_dir" ]]; then
  fail "Backup directory not found: $backup_dir"
else
  if latest_local="$(latest_matching_file "$backup_dir" 'apuesta_*.sql.gz' 2>/dev/null)"; then
    local_age="$(file_age_hours "$latest_local")"
    if python3 - "$local_age" "$local_max_age_hours" <<'PY'
import sys
raise SystemExit(0 if float(sys.argv[1]) <= float(sys.argv[2]) else 1)
PY
    then
      pass "Latest local backup is fresh (${local_age}h <= ${local_max_age_hours}h): ${latest_local}"
    else
      fail "Latest local backup is stale (${local_age}h > ${local_max_age_hours}h): ${latest_local}"
    fi
  else
    fail "No local backup matching apuesta_*.sql.gz found in ${backup_dir}"
  fi
fi

if crontab -l 2>/dev/null | grep -q 'apuesta-backup-rotate'; then
  pass "Local backup cron marker apuesta-backup-rotate present"
else
  warn "Local backup cron marker apuesta-backup-rotate not found in crontab"
fi

back_up_offsite_dir=''
backup_encryption_passphrase=''
if [[ -f "$env_file" ]]; then
  back_up_offsite_dir="$(read_env_value "$env_file" 'BACKUP_OFFSITE_DIR' 2>/dev/null || true)"
  backup_encryption_passphrase="$(read_env_value "$env_file" 'BACKUP_ENCRYPTION_PASSPHRASE' 2>/dev/null || true)"
  pass "Loaded backup posture env from ${env_file}"
else
  warn "Env file not found for offsite backup posture: ${env_file}"
fi

if [[ -n "$back_up_offsite_dir" ]]; then
  if [[ -z "$backup_encryption_passphrase" ]]; then
    fail "BACKUP_ENCRYPTION_PASSPHRASE is empty while BACKUP_OFFSITE_DIR is configured"
  else
    pass "BACKUP_ENCRYPTION_PASSPHRASE configured"
  fi

  if [[ ! -d "$back_up_offsite_dir" ]]; then
    fail "Configured BACKUP_OFFSITE_DIR does not exist: ${back_up_offsite_dir}"
  else
    if latest_offsite="$(latest_matching_file "$back_up_offsite_dir" '*.enc' 2>/dev/null)"; then
      offsite_age="$(file_age_hours "$latest_offsite")"
      if python3 - "$offsite_age" "$offsite_max_age_hours" <<'PY'
import sys
raise SystemExit(0 if float(sys.argv[1]) <= float(sys.argv[2]) else 1)
PY
      then
        pass "Latest offsite backup is fresh (${offsite_age}h <= ${offsite_max_age_hours}h): ${latest_offsite}"
      else
        fail "Latest offsite backup is stale (${offsite_age}h > ${offsite_max_age_hours}h): ${latest_offsite}"
      fi
    else
      fail "No encrypted offsite backup (*.enc) found in ${back_up_offsite_dir}"
    fi
  fi

  if crontab -l 2>/dev/null | grep -q 'apuesta-backup-offsite'; then
    pass "Offsite backup cron marker apuesta-backup-offsite present"
  else
    warn "Offsite backup cron marker apuesta-backup-offsite not found in crontab"
  fi
else
  warn "BACKUP_OFFSITE_DIR is not configured; offsite backup posture was not fully checked"
fi

if [[ "$failures" -gt 0 ]]; then
  exit 2
fi
if [[ "$warnings" -gt 0 ]]; then
  exit 1
fi
exit 0
