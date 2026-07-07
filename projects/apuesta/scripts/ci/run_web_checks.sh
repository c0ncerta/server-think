#!/usr/bin/env bash

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
WEB_DIR="$REPO_ROOT/apps/web"
MODE="${1:-all}"

cd "$WEB_DIR"

case "$MODE" in
  test)
    exec npm run test
    ;;
  build)
    exec npm run build
    ;;
  all)
    npm run test
    exec npm run build
    ;;
  *)
    echo "Usage: $0 [test|build|all]" >&2
    exit 1
    ;;
esac
