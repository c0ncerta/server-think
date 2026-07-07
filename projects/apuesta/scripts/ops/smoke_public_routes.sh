#!/usr/bin/env bash
set -euo pipefail

BASE_URL="${1:-http://localhost:3000}"
ROUTES=(
  "/dashboard"
  "/calendar"
  "/match-analysis"
  "/bet-slip"
)

for route in "${ROUTES[@]}"; do
  status="$(curl -s -o /dev/null -w "%{http_code}" "${BASE_URL}${route}")"
  if [[ "${status}" != "200" ]]; then
    echo "FAIL ${route} -> ${status}"
    exit 1
  fi
  echo "OK   ${route} -> ${status}"
done
