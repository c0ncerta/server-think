#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
Usage:
  scripts/ops/install_warp_debian.sh

Description:
  Installs Cloudflare WARP on Debian using Cloudflare's official apt repository,
  enables the service, and configures the client for full-tunnel WARP + DNS over HTTPS.

Notes:
  - Run this on the Debian host as a sudo-capable user.
  - This script does not connect the tunnel yet; use deploy_public_with_warp.sh next.
EOF
}

if [[ "${1:-}" == "-h" || "${1:-}" == "--help" ]]; then
  usage
  exit 0
fi

if ! command -v sudo >/dev/null 2>&1; then
  echo "sudo is required" >&2
  exit 1
fi

if ! command -v apt-get >/dev/null 2>&1; then
  echo "This script only supports Debian/apt-based systems" >&2
  exit 1
fi

version_codename="${VERSION_CODENAME:-}"
if [[ -z "$version_codename" && -r /etc/os-release ]]; then
  version_codename="$(. /etc/os-release && printf '%s' "${VERSION_CODENAME:-}")"
fi

if [[ -z "$version_codename" ]]; then
  echo "Could not determine VERSION_CODENAME from /etc/os-release" >&2
  exit 1
fi

echo "[warp] installing prerequisites"
sudo apt-get update
sudo apt-get install -y ca-certificates curl gnupg lsb-release

echo "[warp] installing Cloudflare apt repository"
sudo install -m 0755 -d /usr/share/keyrings
curl -fsSL https://pkg.cloudflareclient.com/pubkey.gpg \
  | sudo gpg --yes --dearmor --output /usr/share/keyrings/cloudflare-warp-archive-keyring.gpg

echo \
  "deb [signed-by=/usr/share/keyrings/cloudflare-warp-archive-keyring.gpg] https://pkg.cloudflareclient.com/ ${version_codename} main" \
  | sudo tee /etc/apt/sources.list.d/cloudflare-client.list >/dev/null

echo "[warp] installing cloudflare-warp"
sudo apt-get update
sudo apt-get install -y cloudflare-warp

echo "[warp] enabling service"
sudo systemctl enable --now warp-svc

echo "[warp] configuring client mode"
warp-cli mode warp+doh
warp-cli tunnel protocol set MASQUE

echo "[warp] installation complete"
echo "[warp] next step: run scripts/ops/deploy_public_with_warp.sh"
