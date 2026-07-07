#!/usr/bin/env bash
set -euo pipefail

repo_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"

if [[ -z "${CLOUDFLARE_TUNNEL_TOKEN:-}" ]]; then
  echo "CLOUDFLARE_TUNNEL_TOKEN is required" >&2
  exit 1
fi

if [[ -z "${INTERNAL_SERVICE_TOKEN:-}" ]]; then
  echo "INTERNAL_SERVICE_TOKEN is required" >&2
  exit 1
fi

cd "$repo_dir"

echo "[docker] building private origin"
docker compose build api refresh-worker web

echo "[docker] applying migrations"
docker compose run --rm refresh-worker sh -lc 'alembic upgrade head'

echo "[docker] starting private-origin stack"
docker compose up -d api refresh-worker web caddy cloudflared

echo "[docker] status"
docker compose ps

echo "[next] validate from another network: https://mizzo.lol"
echo "[next] panel project now lives at: /Users/mzzo/git/traffic-panel"
