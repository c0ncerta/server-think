#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
Usage:
  scripts/ops/restore_postgres.sh [--file /path/to/backup.sql.gz] [--service postgres] --force

Description:
  Restores a SQL backup into Postgres container managed by docker compose.
  This operation is destructive: it drops schema public before restore.

Defaults:
  file    -> latest ./backups/*.sql.gz
  service -> postgres
EOF
}

service="postgres"
input_file=""
force="false"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --file)
      input_file="${2:-}"
      shift 2
      ;;
    --service)
      service="${2:-}"
      shift 2
      ;;
    --force)
      force="true"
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

if [[ "$force" != "true" ]]; then
  echo "Refusing to run restore without --force." >&2
  exit 1
fi

if [[ -z "$input_file" ]]; then
  latest="$(ls -1t ./backups/*.sql.gz 2>/dev/null | head -n 1 || true)"
  if [[ -z "$latest" ]]; then
    echo "No backup file found in ./backups. Use --file <path>." >&2
    exit 1
  fi
  input_file="$latest"
fi

if [[ ! -f "$input_file" ]]; then
  echo "Backup file does not exist: $input_file" >&2
  exit 1
fi

echo "[restore] service=${service}"
echo "[restore] input=${input_file}"
echo "[restore] dropping schema public and restoring dump..."

docker compose exec -T "$service" sh -lc \
  'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "DROP SCHEMA IF EXISTS public CASCADE; CREATE SCHEMA public;"'

if [[ "$input_file" == *.gz ]]; then
  gunzip -c "$input_file" | docker compose exec -T "$service" sh -lc \
    'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
else
  cat "$input_file" | docker compose exec -T "$service" sh -lc \
    'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
fi

echo "[restore] done"
