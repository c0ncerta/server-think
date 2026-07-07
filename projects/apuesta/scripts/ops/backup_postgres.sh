#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
Usage:
  scripts/ops/backup_postgres.sh [--output /path/to/file.sql.gz] [--service postgres]

Description:
  Creates a compressed SQL backup from the Postgres container managed by docker compose.

Defaults:
  output  -> ./backups/apuesta_YYYYmmdd_HHMMSS.sql.gz
  service -> postgres
EOF
}

service="postgres"
output=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --output)
      output="${2:-}"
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

if [[ -z "$output" ]]; then
  timestamp="$(date +%Y%m%d_%H%M%S)"
  output="./backups/apuesta_${timestamp}.sql.gz"
fi

mkdir -p "$(dirname "$output")"

echo "[backup] service=${service}"
echo "[backup] output=${output}"

docker compose exec -T "$service" sh -lc \
  'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB"' \
  | gzip >"$output"

echo "[backup] done: ${output}"
