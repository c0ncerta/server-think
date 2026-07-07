#!/usr/bin/env bash
set -euo pipefail

main_branch="${MAIN_BRANCH:-main}"
apuesta_dir="${APUESTA_DIR:-$HOME/git/apuesta}"
traffic_panel_dir="${TRAFFIC_PANEL_DIR:-$HOME/git/traffic-panel}"
deploy_panel="${DEPLOY_PANEL:-1}"

if [[ ! -d "$apuesta_dir/.git" ]]; then
  echo "[error] apuesta repo not found at: $apuesta_dir" >&2
  exit 1
fi

run_apuesta() {
  echo "[apuesta] updating git"
  git -C "$apuesta_dir" fetch origin
  git -C "$apuesta_dir" checkout "$main_branch"
  git -C "$apuesta_dir" pull --ff-only origin "$main_branch"

  echo "[apuesta] building images"
  docker compose -f "$apuesta_dir/docker-compose.yml" build

  echo "[apuesta] applying migrations"
  docker compose -f "$apuesta_dir/docker-compose.yml" run --rm refresh-worker sh -lc 'alembic upgrade head'

  echo "[apuesta] starting stack"
  docker compose -f "$apuesta_dir/docker-compose.yml" up -d

  echo "[apuesta] status"
  docker compose -f "$apuesta_dir/docker-compose.yml" ps
}

run_traffic_panel() {
  if [[ "$deploy_panel" != "1" ]]; then
    echo "[traffic-panel] skipped"
    return
  fi

  if [[ ! -d "$traffic_panel_dir/.git" ]]; then
    echo "[traffic-panel] skipped, repo not found at: $traffic_panel_dir"
    return
  fi

  echo "[traffic-panel] updating git"
  git -C "$traffic_panel_dir" fetch origin
  git -C "$traffic_panel_dir" checkout "$main_branch"
  git -C "$traffic_panel_dir" pull --ff-only origin "$main_branch"

  echo "[traffic-panel] building image"
  docker compose -f "$traffic_panel_dir/docker-compose.yml" build

  echo "[traffic-panel] starting stack"
  docker compose -f "$traffic_panel_dir/docker-compose.yml" up -d

  echo "[traffic-panel] status"
  docker compose -f "$traffic_panel_dir/docker-compose.yml" ps
}

run_apuesta
run_traffic_panel

echo "[done] public checks"
echo "  curl -I https://mizzo.lol"
echo "  curl -I https://www.mizzo.lol"
echo "[done] panel tunnel"
echo "  ssh -p 2222 -L 3100:127.0.0.1:3100 myzzw@myzzwserver.duckdns.org"
