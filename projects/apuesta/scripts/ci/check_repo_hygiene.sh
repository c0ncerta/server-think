#!/usr/bin/env bash

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$REPO_ROOT"

python3 - <<'PY'
from __future__ import annotations

import subprocess
import sys

FORBIDDEN_PATTERNS = (
    ".DS_Store",
    "__pycache__/",
    ".pytest_cache/",
    ".next/",
    "node_modules/",
    "/venv/",
    "/.venv/",
)

result = subprocess.run(
    ["git", "ls-files", "-z"],
    check=True,
    stdout=subprocess.PIPE,
)
tracked = [item for item in result.stdout.decode("utf-8").split("\0") if item]

violations: list[str] = []
for path in tracked:
    normalized = f"/{path}"
    if any(pattern in path or pattern in normalized for pattern in FORBIDDEN_PATTERNS):
        violations.append(path)

if violations:
    print("Tracked generated or local-only artifacts detected:", file=sys.stderr)
    for path in sorted(violations):
        print(f" - {path}", file=sys.stderr)
    sys.exit(1)

print("Repo hygiene check passed.")
PY
