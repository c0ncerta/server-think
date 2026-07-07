#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
Usage:
  scripts/ops/check_host_hardening.sh [--ssh-port 22] [--require-private-ssh yes|no]

Description:
  Checks the host-level security posture expected for the ThinkPad Debian deploy
  and returns an operational exit code:
  - 0 => PASS
  - 1 => WARN
  - 2 => FAIL
EOF
}

ssh_port='22'
require_private_ssh='no'

while [[ $# -gt 0 ]]; do
  case "$1" in
    --ssh-port)
      ssh_port="${2:-}"
      shift 2
      ;;
    --require-private-ssh)
      require_private_ssh="${2:-}"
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

if ! [[ "$ssh_port" =~ ^[0-9]+$ ]] || [[ "$ssh_port" -lt 1 ]] || [[ "$ssh_port" -gt 65535 ]]; then
  echo "--ssh-port must be an integer between 1 and 65535" >&2
  exit 1
fi
if [[ "$require_private_ssh" != 'yes' && "$require_private_ssh" != 'no' ]]; then
  echo "--require-private-ssh must be yes or no" >&2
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

resolve_binary() {
  local name="$1"
  shift
  local candidate

  candidate="$(command -v "$name" 2>/dev/null || true)"
  if [[ -n "$candidate" ]]; then
    printf '%s\n' "$candidate"
    return 0
  fi

  for candidate in "$@"; do
    if [[ -x "$candidate" ]]; then
      printf '%s\n' "$candidate"
      return 0
    fi
  done

  return 1
}

listener_scope() {
  local port="$1"
  python3 - "$port" <<'PY'
import subprocess
import sys

port = sys.argv[1]
try:
    output = subprocess.check_output(["ss", "-ltnH"], text=True, stderr=subprocess.DEVNULL)
except Exception:
    raise SystemExit(2)

scope = "none"
for line in output.splitlines():
    parts = line.split()
    if len(parts) < 4:
        continue
    local = parts[3]
    if not local.endswith(f":{port}"):
        continue
    host = local.rsplit(":", 1)[0]
    host = host.strip("[]")
    if host in {"127.0.0.1", "::1"}:
        scope = "loopback"
        continue
    if host in {"0.0.0.0", "*", "::", ""}:
        print("public")
        raise SystemExit(0)
    print("public")
    raise SystemExit(0)

print(scope)
PY
}

if command -v systemctl >/dev/null 2>&1; then
  if systemctl is-enabled unattended-upgrades >/dev/null 2>&1; then
    pass "unattended-upgrades is enabled"
  else
    warn "unattended-upgrades is not enabled"
  fi
else
  warn "systemctl not available; could not verify unattended-upgrades or services"
fi

ufw_bin="$(resolve_binary ufw /usr/sbin/ufw /usr/bin/ufw || true)"
if [[ -n "$ufw_bin" ]]; then
  ufw_status="$("$ufw_bin" status 2>/dev/null | awk 'NR==1 {print $2}')"
  if [[ "$ufw_status" == 'active' ]]; then
    pass "UFW is active"
  else
    fail "UFW is not active"
  fi
else
  warn "ufw is not installed"
fi

if command -v systemctl >/dev/null 2>&1; then
  if systemctl is-active fail2ban >/dev/null 2>&1; then
    pass "fail2ban service is active"
    fail2ban_client_bin="$(resolve_binary fail2ban-client /usr/bin/fail2ban-client /usr/sbin/fail2ban-client || true)"
    if [[ -n "$fail2ban_client_bin" ]] && "$fail2ban_client_bin" status sshd >/dev/null 2>&1; then
      pass "fail2ban sshd jail is active"
    elif [[ -n "$fail2ban_client_bin" ]] && "$fail2ban_client_bin" status >/dev/null 2>&1; then
      jail_list="$("$fail2ban_client_bin" status 2>/dev/null | awk -F': ' '/Jail list:/{print $2}')"
      if [[ "$jail_list" == *sshd* ]]; then
        pass "fail2ban sshd jail is active"
      else
        warn "fail2ban sshd jail is not present in the jail list"
      fi
    else
      warn "fail2ban sshd jail is not active or fail2ban-client is unavailable"
    fi
  else
    warn "fail2ban service is not active"
  fi
fi

sshd_bin="$(resolve_binary sshd /usr/sbin/sshd /usr/bin/sshd || true)"

if [[ -n "$sshd_bin" ]]; then
  sshd_dump="$("$sshd_bin" -T 2>/dev/null || true)"
  if [[ -n "$sshd_dump" ]]; then
    if grep -q '^passwordauthentication no$' <<<"$sshd_dump"; then
      pass "sshd PasswordAuthentication is disabled"
    else
      fail "sshd PasswordAuthentication is not disabled"
    fi
    if grep -Eq '^permitrootlogin (no|prohibit-password)$' <<<"$sshd_dump"; then
      pass "sshd root login is hardened"
    else
      fail "sshd PermitRootLogin is too permissive"
    fi
  else
    sshd_static_dump="$(grep -RhiE '^(PasswordAuthentication|PermitRootLogin|PubkeyAuthentication)' /etc/ssh/sshd_config /etc/ssh/sshd_config.d/* 2>/dev/null || true)"
    if [[ -n "$sshd_static_dump" ]]; then
      if grep -qi '^PasswordAuthentication no$' <<<"$sshd_static_dump"; then
        pass "sshd PasswordAuthentication is disabled (static config)"
      else
        fail "sshd PasswordAuthentication is not disabled"
      fi
      if grep -Eqi '^PermitRootLogin (no|prohibit-password)$' <<<"$sshd_static_dump"; then
        pass "sshd root login is hardened (static config)"
      else
        fail "sshd PermitRootLogin is too permissive"
      fi
    else
      warn "Could not inspect sshd effective configuration with sshd -T"
    fi
  fi
else
  warn "sshd binary not available; could not verify SSH settings"
fi

tailscale_active='no'
if command -v systemctl >/dev/null 2>&1 && systemctl is-active tailscaled >/dev/null 2>&1; then
  tailscale_active='yes'
  pass "tailscaled service is active"
elif command -v tailscale >/dev/null 2>&1 && tailscale status >/dev/null 2>&1; then
  tailscale_active='yes'
  pass "tailscale reports an active status"
else
  warn "tailscale is not active"
fi

for internal_port in 3000 8000 5432; do
  scope="$(listener_scope "$internal_port" || true)"
  if [[ "$scope" == 'public' ]]; then
    fail "Port ${internal_port} is listening beyond loopback"
  elif [[ "$scope" == 'loopback' ]]; then
    pass "Port ${internal_port} is bound only to loopback"
  elif [[ "$scope" == 'none' ]]; then
    pass "Port ${internal_port} is not exposed on the host"
  else
    warn "Could not determine listener scope for port ${internal_port}"
  fi
done

ssh_scope="$(listener_scope "$ssh_port" || true)"
if [[ "$ssh_scope" == 'public' ]]; then
  if [[ "$require_private_ssh" == 'yes' ]]; then
    fail "SSH port ${ssh_port} is publicly reachable while private-only SSH is required"
  else
    warn "SSH port ${ssh_port} is publicly reachable"
  fi
elif [[ "$ssh_scope" == 'loopback' ]]; then
  pass "SSH port ${ssh_port} is bound only to loopback"
elif [[ "$ssh_scope" == 'none' ]]; then
  pass "SSH port ${ssh_port} is not listening"
else
  warn "Could not determine listener scope for SSH port ${ssh_port}"
fi

if [[ "$require_private_ssh" == 'yes' && "$tailscale_active" != 'yes' ]]; then
  warn "Private-only SSH is required but Tailscale is not active"
fi

if [[ "$failures" -gt 0 ]]; then
  exit 2
fi
if [[ "$warnings" -gt 0 ]]; then
  exit 1
fi
exit 0
