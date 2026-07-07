#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
Usage:
  scripts/ops/check_docker_env_sync.sh

Description:
  Validates the Docker/env configuration contract to avoid drift between:
  - docker-compose.yml
  - .env (if present)
  - .env.example
  - apps/api/app/core/settings.py

Notes:
  BACKUP_* variables are intentionally excluded because they are host-ops only.
  .env may omit variables that already have safe defaults in docker-compose.yml.
EOF
}

if [[ "${1:-}" == "-h" || "${1:-}" == "--help" ]]; then
  usage
  exit 0
fi

repo_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
compose_file="${repo_dir}/docker-compose.yml"
env_file="${repo_dir}/.env"
env_example_file="${repo_dir}/.env.example"
settings_file="${repo_dir}/apps/api/app/core/settings.py"

for required_file in "$compose_file" "$env_example_file" "$settings_file"; do
  if [[ ! -f "$required_file" ]]; then
    echo "[FAIL] Missing required file: $required_file" >&2
    exit 1
  fi
done

tmpdir="$(mktemp -d)"
trap 'rm -rf "$tmpdir"' EXIT

extract_env_example_keys() {
  awk -F= '/^[A-Z0-9_]+=/{print $1}' "$env_example_file" | sort -u
}

extract_env_real_keys() {
  awk -F= '/^[A-Z0-9_]+=/{print $1}' "$env_file" | sort -u
}

extract_settings_keys() {
  awk '/^[[:space:]]+[A-Z0-9_]+:[[:space:]]/ {k=$1; sub(":", "", k); print k}' "$settings_file" | sort -u
}

extract_compose_service_env_keys() {
  local service="$1"
  awk -v svc="$service" '
    $0 ~ "^  " svc ":" {
      in_svc=1
      in_env=0
      next
    }
    in_svc && $0 ~ "^  [a-zA-Z0-9_-]+:" && $0 !~ "^  " svc ":" {
      in_svc=0
      in_env=0
    }
    in_svc && $0 ~ "^    environment:" {
      in_env=1
      next
    }
    in_env && $0 ~ "^    [a-zA-Z0-9_-]+:" && $0 !~ "^    environment:" {
      in_env=0
    }
    in_env && $0 ~ "^      [A-Z0-9_]+:" {
      line=$0
      sub(/^      /, "", line)
      sub(/:.*/, "", line)
      print line
    }
  ' "$compose_file" | sort -u
}

extract_compose_service_build_arg_keys() {
  local service="$1"
  awk -v svc="$service" '
    $0 ~ "^  " svc ":" {
      in_svc=1
      in_build=0
      in_args=0
      next
    }
    in_svc && $0 ~ "^  [a-zA-Z0-9_-]+:" && $0 !~ "^  " svc ":" {
      in_svc=0
      in_build=0
      in_args=0
    }
    in_svc && $0 ~ "^    build:" {
      in_build=1
      in_args=0
      next
    }
    in_build && $0 ~ "^    [a-zA-Z0-9_-]+:" && $0 !~ "^    build:" {
      in_build=0
      in_args=0
    }
    in_build && $0 ~ "^      args:" {
      in_args=1
      next
    }
    in_args && $0 ~ "^      [a-zA-Z0-9_-]+:" && $0 !~ "^      args:" {
      in_args=0
    }
    in_args && $0 ~ "^        [A-Z0-9_]+:" {
      line=$0
      sub(/^        /, "", line)
      sub(/:.*/, "", line)
      print line
    }
  ' "$compose_file" | sort -u
}

filter_out_pattern() {
  local pattern="$1"
  local input_file="$2"
  local output_file="$3"
  awk -v pattern="$pattern" '!($0 ~ pattern)' "$input_file" > "$output_file"
}

extract_env_example_keys > "$tmpdir/env_all.txt"
has_real_env=0
if [[ -f "$env_file" ]]; then
  extract_env_real_keys > "$tmpdir/env_real.txt"
  has_real_env=1
fi
extract_settings_keys > "$tmpdir/settings_all.txt"
extract_compose_service_env_keys api > "$tmpdir/compose_api_env.txt"
extract_compose_service_env_keys web > "$tmpdir/compose_web_env.txt"
extract_compose_service_build_arg_keys web > "$tmpdir/compose_web_args.txt"

awk '/^(NEXT_PUBLIC_[A-Z0-9_]+|API_INTERNAL_BASE_URL|INTERNAL_SERVICE_TOKEN|NODE_OPTIONS|NEXTAUTH_[A-Z0-9_]+|ADMIN_AUTH_TOKEN_SECRET|ADMIN_WEB_SESSION_[A-Z0-9_]+|ADMIN_SESSION_COOKIE_DOMAIN)$/' \
  "$tmpdir/env_all.txt" > "$tmpdir/env_web_runtime_expected.txt"

awk '/^(NEXT_PUBLIC_[A-Z0-9_]+|API_INTERNAL_BASE_URL|INTERNAL_SERVICE_TOKEN|NEXTAUTH_[A-Z0-9_]+|ADMIN_SESSION_COOKIE_DOMAIN)$/' \
  "$tmpdir/env_all.txt" > "$tmpdir/env_web_build_expected.txt"

awk '!/^(NEXT_PUBLIC_[A-Z0-9_]+|API_INTERNAL_BASE_URL|POSTGRES_DB|POSTGRES_USER|POSTGRES_PASSWORD|POSTGRES_PORT|BACKUP_[A-Z0-9_]+|NEXTAUTH_[A-Z0-9_]+|ADMIN_GATE_[A-Z0-9_]+|PUBLIC_DOMAIN|CLOUDFLARE_TUNNEL_TOKEN|NODE_OPTIONS|ADMIN_WEB_SESSION_[A-Z0-9_]+|ADMIN_SESSION_COOKIE_DOMAIN)$/' \
  "$tmpdir/env_all.txt" > "$tmpdir/env_api_expected.txt"

filter_out_pattern '^(APP_RUNTIME_ROLE|UVICORN_[A-Z0-9_]+)$' \
  "$tmpdir/compose_api_env.txt" "$tmpdir/compose_api_settings_expected.txt"
filter_out_pattern '^(UVICORN_[A-Z0-9_]+)$' \
  "$tmpdir/env_api_expected.txt" "$tmpdir/env_api_settings_expected.txt"

comm -23 "$tmpdir/env_api_expected.txt" "$tmpdir/compose_api_env.txt" \
  > "$tmpdir/missing_api_vars_in_compose.txt"
comm -23 "$tmpdir/env_web_runtime_expected.txt" "$tmpdir/compose_web_env.txt" \
  > "$tmpdir/missing_web_vars_in_compose_env.txt"
comm -23 "$tmpdir/env_web_build_expected.txt" "$tmpdir/compose_web_args.txt" \
  > "$tmpdir/missing_web_vars_in_compose_args.txt"

comm -13 "$tmpdir/env_all.txt" "$tmpdir/compose_api_env.txt" \
  > "$tmpdir/undocumented_api_vars_in_compose.txt"
comm -13 "$tmpdir/env_all.txt" "$tmpdir/compose_web_env.txt" \
  > "$tmpdir/undocumented_web_env_vars_in_compose.txt"
comm -13 "$tmpdir/env_all.txt" "$tmpdir/compose_web_args.txt" \
  > "$tmpdir/undocumented_web_arg_vars_in_compose.txt"
filter_out_pattern '^(APP_RUNTIME_ROLE)$' \
  "$tmpdir/undocumented_api_vars_in_compose.txt" "$tmpdir/undocumented_api_vars_in_compose_filtered.txt"

comm -23 "$tmpdir/compose_api_settings_expected.txt" "$tmpdir/settings_all.txt" \
  > "$tmpdir/compose_api_vars_missing_in_settings.txt"
comm -23 "$tmpdir/env_api_settings_expected.txt" "$tmpdir/settings_all.txt" \
  > "$tmpdir/env_api_vars_missing_in_settings.txt"

comm -23 "$tmpdir/env_web_build_expected.txt" "$tmpdir/compose_web_env.txt" \
  > "$tmpdir/web_build_vars_missing_in_env.txt"
comm -23 "$tmpdir/compose_web_args.txt" "$tmpdir/compose_web_env.txt" \
  > "$tmpdir/web_env_vars_missing_in_build_args.txt"

failures=0
env_warnings=0
config_warnings=0
report() {
  local title="$1"
  local file="$2"
  if [[ -s "$file" ]]; then
    failures=$((failures + 1))
    echo "[FAIL] $title"
    sed 's/^/  - /' "$file"
  fi
}

warn_report() {
  local title="$1"
  local file="$2"
  if [[ -s "$file" ]]; then
    config_warnings=$((config_warnings + 1))
    echo "[WARN] $title"
    sed 's/^/  - /' "$file"
  fi
}

if [[ "$has_real_env" -eq 1 ]]; then
  comm -23 "$tmpdir/env_all.txt" "$tmpdir/env_real.txt" \
    > "$tmpdir/missing_vars_in_real_env.txt"
  comm -13 "$tmpdir/env_all.txt" "$tmpdir/env_real.txt" \
    > "$tmpdir/extra_vars_in_real_env.txt"
  filter_out_pattern '^(ADMIN_API_KEY|NEXT_PUBLIC_ADMIN_API_KEY)$' \
    "$tmpdir/extra_vars_in_real_env.txt" "$tmpdir/extra_vars_in_real_env_filtered.txt"
fi

report "API vars in .env.example missing in docker-compose api.environment" \
  "$tmpdir/missing_api_vars_in_compose.txt"
report "Web vars in .env.example missing in docker-compose web.environment" \
  "$tmpdir/missing_web_vars_in_compose_env.txt"
report "Web vars in .env.example missing in docker-compose web.build.args" \
  "$tmpdir/missing_web_vars_in_compose_args.txt"
report "API vars in docker-compose api.environment are undocumented in .env.example" \
  "$tmpdir/undocumented_api_vars_in_compose_filtered.txt"
report "Web vars in docker-compose web.environment are undocumented in .env.example" \
  "$tmpdir/undocumented_web_env_vars_in_compose.txt"
report "Web build args in docker-compose are undocumented in .env.example" \
  "$tmpdir/undocumented_web_arg_vars_in_compose.txt"
report "API vars in docker-compose api.environment missing in settings.py" \
  "$tmpdir/compose_api_vars_missing_in_settings.txt"
report "API vars in .env.example missing in settings.py" \
  "$tmpdir/env_api_vars_missing_in_settings.txt"
report "Web build-time vars missing in web.environment (compose)" \
  "$tmpdir/web_build_vars_missing_in_env.txt"
report "Web build args missing in web.environment (compose)" \
  "$tmpdir/web_env_vars_missing_in_build_args.txt"
if [[ "$has_real_env" -eq 1 ]]; then
  warn_report "Vars in .env.example missing in .env" "$tmpdir/missing_vars_in_real_env.txt"
  report "Vars in .env not documented in .env.example" "$tmpdir/extra_vars_in_real_env_filtered.txt"
else
  env_warnings=$((env_warnings + 1))
  echo "[WARN] .env not found. Real-env checks were skipped."
fi

if [[ "$failures" -gt 0 ]]; then
  echo
  echo "[FAIL] Docker/env/settings contract drift detected."
  echo "       Update docker-compose.yml, .env.example and settings.py together."
  exit 2
fi

if [[ "$config_warnings" -gt 0 || "$env_warnings" -gt 0 ]]; then
  echo
fi

echo "[PASS] Docker/env/settings contract is synchronized."
