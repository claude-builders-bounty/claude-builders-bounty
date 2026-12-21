#!/usr/bin/env bash
# Generate a structured CHANGELOG.md from git history.
# Usage: bash changelog.sh [--update] [--version X.Y.Z] [--dry-run] ...
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if ! command -v python3 >/dev/null 2>&1; then
  echo "error: python3 is required (3.8+, standard library only)" >&2
  exit 1
fi
if ! command -v git >/dev/null 2>&1; then
  echo "error: git is required" >&2
  exit 1
fi

exec python3 "$SCRIPT_DIR/generate_changelog.py" "$@"
