#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
Usage:
  scripts/ops/check_security_baseline.sh [--public-base-url https://tu-dominio.com] [--api-base-url http://localhost:8000] [--env-file ./.env] [--admin-gate-username <user>] [--admin-gate-password <pass>] [--require-private-ssh yes|no]

Description:
  Runs the production security baseline checks for the Apuesta deployment and
  returns an operational exit code:
  - 0 => PASS
  - 1 => WARN
  - 2 => FAIL
EOF
}

repo_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
public_base_url='http://localhost:3000'
api_base_url='http://localhost:8000'
env_file="${repo_dir}/.env"
admin_gate_username="${ADMIN_GATE_USERNAME:-}"
admin_gate_password="${ADMIN_GATE_PASSWORD:-}"
require_private_ssh='no'

while [[ $# -gt 0 ]]; do
  case "$1" in
    --public-base-url)
      public_base_url="${2:-}"
      shift 2
      ;;
    --api-base-url)
      api_base_url="${2:-}"
      shift 2
      ;;
    --env-file)
      env_file="${2:-}"
      shift 2
      ;;
    --admin-gate-username)
      admin_gate_username="${2:-}"
      shift 2
      ;;
    --admin-gate-password)
      admin_gate_password="${2:-}"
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

report_subcheck() {
  local label="$1"
  local exit_code="$2"
  local output="$3"

  if [[ -n "$output" ]]; then
    printf '%s\n' "$output" | sed 's/^/  /'
  fi

  case "$exit_code" in
    0)
      pass "${label} check passed"
      ;;
    1)
      warn "${label} check has warnings"
      ;;
    *)
      fail "${label} check failed"
      ;;
  esac
}

run_subcheck() {
  local label="$1"
  shift
  local output
  local exit_code
  set +e
  output="$("$@" 2>&1)"
  exit_code=$?
  set -e
  report_subcheck "$label" "$exit_code" "$output"
}

is_placeholder_secret() {
  local value="$1"
  case "$value" in
    ''|change-me*|your-*|owner@example.com|admin-gate|localhost)
      return 0
      ;;
    *)
      return 1
      ;;
  esac
}

secret_value() {
  local key="$1"
  python3 - "$env_file" "$key" <<'PY'
import pathlib
import sys

env_path = pathlib.Path(sys.argv[1])
key = sys.argv[2]
if not env_path.exists():
    raise SystemExit(1)
for raw_line in env_path.read_text().splitlines():
    line = raw_line.strip()
    if not line or line.startswith("#") or "=" not in line:
        continue
    name, value = line.split("=", 1)
    if name.strip() == key:
        print(value.strip())
        raise SystemExit(0)
raise SystemExit(1)
PY
}

docker_service_running() {
  local service="$1"
  docker compose ps --services --status running 2>/dev/null | grep -qx "$service"
}

api_docs_status() {
  local path="$1"
  local status
  status="$(curl -ksS -o /dev/null -w '%{http_code}' "${api_base_url%/}${path}" 2>/dev/null || true)"
  if [[ "$status" != '000' && -n "$status" ]]; then
    echo "$status"
    return 0
  fi
  if docker_service_running 'api'; then
    docker compose exec -T api python - "$path" <<'PY'
import sys
import urllib.error
import urllib.request

path = sys.argv[1]
url = f"http://127.0.0.1:8000{path}"
try:
    with urllib.request.urlopen(url, timeout=5) as response:
        print(response.status)
except urllib.error.HTTPError as exc:
    print(exc.code)
except Exception:
    print("000")
PY
    return 0
  fi
  echo '000'
}

echo "[baseline] public_base_url=${public_base_url}"
echo "[baseline] api_base_url=${api_base_url}"
echo "[baseline] env_file=${env_file}"

run_subcheck "Docker/env sync" "${repo_dir}/scripts/ops/check_docker_env_sync.sh"

if [[ -f "$env_file" ]]; then
  critical_secret_keys=(
    NEXTAUTH_SECRET
    ADMIN_AUTH_TOKEN_SECRET
    INTERNAL_SERVICE_TOKEN
    ADMIN_GATE_BCRYPT_HASH
  )
  critical_required_keys=(
    ADMIN_GATE_USERNAME
  )
  warning_keys=(
    AUTH_SMTP_HOST
    AUTH_SMTP_USERNAME
    AUTH_SMTP_PASSWORD
    BACKUP_OFFSITE_DIR
    BACKUP_ENCRYPTION_PASSPHRASE
    CLOUDFLARE_TUNNEL_TOKEN
  )

  for key in "${critical_secret_keys[@]}"; do
    value="$(secret_value "$key" 2>/dev/null || true)"
    if is_placeholder_secret "$value"; then
      fail "Critical secret ${key} is missing or still using a placeholder value"
    else
      pass "Critical secret ${key} is configured"
    fi
  done

  for key in "${critical_required_keys[@]}"; do
    value="$(secret_value "$key" 2>/dev/null || true)"
    if [[ -z "$value" ]]; then
      fail "Critical configuration ${key} is empty"
    else
      pass "Critical configuration ${key} is configured"
    fi
  done

  for key in "${warning_keys[@]}"; do
    value="$(secret_value "$key" 2>/dev/null || true)"
    if [[ -z "$value" ]]; then
      warn "Operational secret ${key} is empty"
    else
      pass "Operational secret ${key} is configured"
    fi
  done

  if [[ -z "$admin_gate_username" ]]; then
    admin_gate_username="$(secret_value 'ADMIN_GATE_USERNAME' 2>/dev/null || true)"
  fi
  if [[ -z "$admin_gate_password" ]]; then
    admin_gate_password="$(secret_value 'ADMIN_GATE_PASSWORD' 2>/dev/null || true)"
  fi
else
  fail "Env file not found: ${env_file}"
fi

for service in postgres valkey api web caddy; do
  if docker_service_running "$service"; then
    pass "Docker service ${service} is running"
  else
    fail "Docker service ${service} is not running"
  fi
done

if docker_service_running 'refresh-worker'; then
  pass "Docker service refresh-worker is running"
else
  warn "Docker service refresh-worker is not running"
fi

if docker_service_running 'cloudflared'; then
  pass "Docker service cloudflared is running"
  if docker compose logs --tail=50 cloudflared 2>/dev/null | grep -q 'Registered tunnel connection'; then
    pass "Cloudflare tunnel registered recently"
  else
    warn "Cloudflare tunnel logs do not show a recent registered connection"
  fi
else
  warn "Docker service cloudflared is not running"
fi

if docker_service_running 'caddy'; then
  if docker compose exec -T caddy grep -q '@admin_perimeter' /etc/caddy/Caddyfile; then
    pass "Active Caddyfile contains @admin_perimeter"
  else
    fail "Active Caddyfile inside caddy container does not contain @admin_perimeter"
  fi

  if docker compose exec -T caddy grep -q 'header_up X-Admin-Gate perimeter' /etc/caddy/Caddyfile; then
    pass "Active Caddyfile propagates X-Admin-Gate perimeter header"
  else
    fail "Active Caddyfile inside caddy container does not set X-Admin-Gate perimeter"
  fi
fi

run_subcheck "Public routes smoke" "${repo_dir}/scripts/ops/smoke_public_routes.sh" "$public_base_url"

if [[ -n "$admin_gate_username" && -n "$admin_gate_password" ]]; then
  run_subcheck "Protected routes smoke" env "ADMIN_GATE_USERNAME=${admin_gate_username}" "ADMIN_GATE_PASSWORD=${admin_gate_password}" "${repo_dir}/scripts/ops/smoke_protected_routes.sh" "$public_base_url"
else
  run_subcheck "Protected routes smoke" "${repo_dir}/scripts/ops/smoke_protected_routes.sh" "$public_base_url"
  warn "ADMIN_GATE_USERNAME/ADMIN_GATE_PASSWORD were not available for the authenticated /acceso smoke"
fi

for api_docs_path in /docs /redoc /openapi.json; do
  status="$(api_docs_status "$api_docs_path")"
  if [[ "$status" == '200' ]]; then
    fail "API docs endpoint ${api_docs_path} is publicly reachable on ${api_base_url}"
  elif [[ "$status" == '000' ]]; then
    warn "Could not reach ${api_base_url}${api_docs_path} to verify docs exposure"
  else
    pass "API docs endpoint ${api_docs_path} is not exposed (${status})"
  fi
done

run_subcheck "Backup posture" "${repo_dir}/scripts/ops/check_backup_posture.sh" "--env-file" "$env_file"
run_subcheck "Host hardening" "${repo_dir}/scripts/ops/check_host_hardening.sh" "--require-private-ssh" "$require_private_ssh"

cron_markers=(
  apuesta-backup-rotate
  apuesta-backup-offsite
  apuesta-ops-guard
  apuesta-security-review
)
if crontab_output="$(crontab -l 2>/dev/null)"; then
  for marker in "${cron_markers[@]}"; do
    if grep -q "$marker" <<<"$crontab_output"; then
      pass "Crontab marker ${marker} is installed"
    else
      warn "Crontab marker ${marker} is not installed"
    fi
  done
else
  warn "No crontab found for the current user"
fi

echo "[baseline] summary failures=${failures} warnings=${warnings}"

if [[ "$failures" -gt 0 ]]; then
  exit 2
fi
if [[ "$warnings" -gt 0 ]]; then
  exit 1
fi
exit 0
