#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
Usage:
  scripts/ops/backup_postgres_rotate.sh [--dir ./backups] [--keep 14] [--service postgres]

Description:
  Creates a new backup and prunes old backups, keeping only N most recent files.
EOF
}

dir="./backups"
keep="14"
service="postgres"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dir)
      dir="${2:-}"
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

mkdir -p "$dir"

scripts/ops/backup_postgres.sh --output "${dir}/apuesta_$(date +%Y%m%d_%H%M%S).sql.gz" --service "$service"

mapfile -t backups < <(ls -1t "${dir}"/apuesta_*.sql.gz 2>/dev/null || true)
if [[ "${#backups[@]}" -le "$keep" ]]; then
  echo "[rotate] no prune needed (count=${#backups[@]} keep=${keep})"
  exit 0
fi

for old_file in "${backups[@]:$keep}"; do
  rm -f "$old_file"
  echo "[rotate] removed ${old_file}"
done

echo "[rotate] kept newest ${keep} backups in ${dir}"
