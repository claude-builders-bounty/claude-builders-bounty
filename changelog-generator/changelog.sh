#!/usr/bin/env bash
# changelog.sh — thin wrapper around generate_changelog.py (bounty #1).
# Accepts the same options: [--repo PATH] [--since REF] [--all] [-o OUTPUT]
set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

PY=""
# Verify the interpreter actually runs: on Windows, `python3` may resolve to
# the Microsoft Store stub alias that fails; `py` is the official launcher.
for CANDIDATE in python3 python py; do
    if command -v "$CANDIDATE" >/dev/null 2>&1 \
        && "$CANDIDATE" -c "import sys" >/dev/null 2>&1; then
        PY="$CANDIDATE"
        break
    fi
done

if [ -z "$PY" ]; then
    echo "error: Python 3 is required but was not found (tried python3, python, py)." >&2
    exit 2
fi

exec "$PY" "$DIR/generate_changelog.py" "$@"
