#!/usr/bin/env bash
set -euo pipefail

echo "[ufw] allowing ssh on 2222/tcp"
sudo ufw allow 2222/tcp

echo "[ufw] denying direct origin http/https"
sudo ufw deny 80/tcp
sudo ufw deny 443/tcp

echo "[ufw] reloading"
sudo ufw reload
sudo ufw status verbose
