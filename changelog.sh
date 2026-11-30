#!/bin/bash
# Generate CHANGELOG.md from git history
# Usage: ./changelog.sh [--since TAG] [--output CHANGELOG.md]

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
python3 "$SCRIPT_DIR/changelog.py" "$@"