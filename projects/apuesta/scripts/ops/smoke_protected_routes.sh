#!/usr/bin/env bash
set -euo pipefail

BASE_URL="${1:-http://localhost:3000}"
ADMIN_USER="${ADMIN_GATE_USERNAME:-}"
ADMIN_PASS="${ADMIN_GATE_PASSWORD:-}"
ROUTES=("/ajustes" "/odds-manual" "/pipeline-verification")

access_status="$(curl -s -o /dev/null -w "%{http_code}" "${BASE_URL}/acceso")"
if [[ "${access_status}" != "401" && "${access_status}" != "200" ]]; then
  echo "FAIL /acceso -> expected 200 (direct web) or 401 (perimeter), got ${access_status}"
  exit 1
fi
if [[ "${access_status}" == "401" ]]; then
  echo "OK   /acceso -> perimeter ${access_status}"
else
  echo "OK   /acceso -> login page ${access_status}"
fi

for route in "${ROUTES[@]}"; do
  status="$(curl -s -o /dev/null -w "%{http_code}" "${BASE_URL}${route}")"
  if [[ "${status}" == "401" ]]; then
    echo "OK   ${route} -> perimeter ${status}"
    continue
  fi

  location="$(curl -sI "${BASE_URL}${route}" | tr -d '\r' | awk 'BEGIN{IGNORECASE=1}/^location:/{print $2}')"
  if [[ "${location}" != *"/acceso"* ]]; then
    echo "FAIL ${route} -> expected perimeter 401 or redirect to /acceso, got status=${status} location=${location:-<none>}"
    exit 1
  fi
  echo "OK   ${route} -> redirect ${location}"
done

token_status="$(curl -s -o /dev/null -w "%{http_code}" "${BASE_URL}/api/auth/admin-token")"
if [[ "${token_status}" != "401" ]]; then
  echo "FAIL /api/auth/admin-token -> expected 401, got ${token_status}"
  exit 1
fi
echo "OK   /api/auth/admin-token -> ${token_status}"

auth_status="$(curl -s -o /dev/null -w "%{http_code}" -X POST "${BASE_URL}/api/v1/auth/request-code" -H 'Content-Type: application/json' -d '{"email":"not-an-email"}')"
if [[ "${auth_status}" != "401" && "${auth_status}" != "422" ]]; then
  echo "FAIL /api/v1/auth/request-code -> expected 401 (perimeter) or 422 (app validation), got ${auth_status}"
  exit 1
fi
if [[ "${auth_status}" == "401" ]]; then
  echo "OK   /api/v1/auth/request-code -> perimeter ${auth_status}"
else
  echo "OK   /api/v1/auth/request-code -> validation ${auth_status}"
fi

if [[ -n "${ADMIN_USER}" && -n "${ADMIN_PASS}" ]]; then
  access_status="$(curl -s -o /dev/null -w "%{http_code}" -u "${ADMIN_USER}:${ADMIN_PASS}" "${BASE_URL}/acceso")"
  if [[ "${access_status}" != "200" ]]; then
    echo "FAIL authenticated /acceso -> ${access_status}"
    exit 1
  fi
  echo "OK   authenticated /acceso -> ${access_status}"
fi
