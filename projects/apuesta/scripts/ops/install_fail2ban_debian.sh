#!/usr/bin/env bash
set -euo pipefail

echo "[fail2ban] installing package"
sudo apt-get update
sudo apt-get install -y fail2ban

echo "[fail2ban] writing sshd jail for port 2222"
sudo install -d /etc/fail2ban/jail.d
sudo tee /etc/fail2ban/jail.d/apuesta-sshd.local >/dev/null <<'EOF'
[sshd]
enabled = true
port = 2222
backend = systemd
maxretry = 5
findtime = 10m
bantime = 1h
EOF

echo "[fail2ban] enabling service"
sudo systemctl enable --now fail2ban
sudo fail2ban-client status sshd || true
