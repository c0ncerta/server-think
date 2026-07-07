#!/usr/bin/env bash
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VENV_PATH="$PROJECT_ROOT/.venv-match-provider"

python3 -m venv "$VENV_PATH"
. "$VENV_PATH/bin/activate"

python -m pip install -r "$PROJECT_ROOT/scripts/requirements-match-provider.txt"
python -m playwright install chromium

echo
echo "Proveedor de partidos listo."
echo "Usa MATCH_PROVIDER_PYTHON=$VENV_PATH/bin/python en tu .env si quieres fijar este entorno."
