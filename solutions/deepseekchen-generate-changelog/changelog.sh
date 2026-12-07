#!/usr/bin/env bash
# Generate a CHANGELOG.md from git history since the last tag.
# Usage: bash <skill-dir>/changelog.sh [--version 1.2.0] [--update CHANGELOG.md] [--repo-url URL]
# Runs from any directory: the script finds generate_changelog.py next to itself.
set -eu

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

# `python3` is a Microsoft Store stub on Windows: it exists on PATH but cannot
# run code, so fall back to `python` before giving up.
PYTHON="${PYTHON:-python3}"
if ! command -v "$PYTHON" >/dev/null 2>&1 || ! "$PYTHON" -c "import sys" >/dev/null 2>&1; then
  PYTHON="python"
fi
if ! command -v "$PYTHON" >/dev/null 2>&1 || ! "$PYTHON" -c "import sys" >/dev/null 2>&1; then
  echo "changelog.sh: no working Python interpreter found (tried python3 and python)." >&2
  echo "changelog.sh: set PYTHON=/path/to/python and retry." >&2
  exit 127
fi

exec "$PYTHON" "$SCRIPT_DIR/scripts/generate_changelog.py" "$@"
