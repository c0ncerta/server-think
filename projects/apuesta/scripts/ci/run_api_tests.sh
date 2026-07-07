#!/usr/bin/env bash

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
API_DIR="$REPO_ROOT/apps/api"

if [[ -x "$API_DIR/venv/bin/pytest" ]]; then
  exec "$API_DIR/venv/bin/pytest" -q "$API_DIR/tests"
fi

exec python3 -m pytest -q "$API_DIR/tests"
