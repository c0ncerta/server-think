#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
Usage:
  scripts/ops/deploy_public_with_warp.sh [--repo-dir /home/user/git/apuesta]

Description:
  Connects Cloudflare WARP, verifies outbound access to Docker's Cloudflare R2 host,
  opens HTTP/HTTPS in UFW, pulls required images, and launches the public Docker deployment.

Notes:
  - Run this on the Debian host after install_warp_debian.sh.
  - Caddyfile must already contain the real public domain, not the placeholder.
EOF
}

repo_dir=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --repo-dir)
      repo_dir="${2:-}"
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

if [[ -z "$repo_dir" ]]; then
  repo_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
fi

caddyfile="${repo_dir}/infra/caddy/Caddyfile"
r2_host="https://docker-images-prod.6aa30f8b08e16409b46e0173d6de2f56.r2.cloudflarestorage.com"

if ! command -v warp-cli >/dev/null 2>&1; then
  echo "warp-cli is not installed; run scripts/ops/install_warp_debian.sh first" >&2
  exit 1
fi

if [[ ! -f "$caddyfile" ]]; then
  echo "Missing Caddyfile: $caddyfile" >&2
  exit 1
fi

if grep -q 'tu-dominio\.com' "$caddyfile"; then
  echo "Replace tu-dominio.com in $caddyfile before deploying" >&2
  exit 1
fi

echo "[warp] ensuring service is active"
sudo systemctl enable --now warp-svc

echo "[warp] registering if needed"
if ! warp-cli registration show >/dev/null 2>&1; then
  warp-cli registration new
fi

echo "[warp] configuring tunnel"
warp-cli mode warp+doh
warp-cli tunnel protocol set MASQUE

echo "[warp] connecting"
warp-cli connect
sleep 5

echo "[warp] status"
warp-cli status

echo "[warp] verifying Cloudflare trace"
trace_output="$(curl -fsSL --max-time 20 https://www.cloudflare.com/cdn-cgi/trace)"
printf '%s\n' "$trace_output" | grep '^warp=on$' >/dev/null

echo "[warp] verifying Docker blob host reachability"
curl -4I --max-time 20 "$r2_host" >/dev/null

echo "[firewall] allowing HTTP/HTTPS"
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw reload
sudo ufw status verbose

echo "[docker] restarting daemon once"
sudo systemctl restart docker

echo "[docker] pulling required images"
sudo docker pull caddy:2
sudo docker pull postgres:16-alpine
sudo docker pull node:20-alpine
sudo docker pull python:3.12-slim

echo "[docker] launching public deployment"
cd "$repo_dir"
sudo docker compose up -d --build

echo "[docker] deployment status"
sudo docker compose ps
sudo docker compose logs --tail=200 caddy

echo "[done] verify from another network: https://<your-domain>"
