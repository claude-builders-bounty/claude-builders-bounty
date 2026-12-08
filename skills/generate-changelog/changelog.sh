#!/bin/bash
# Generate CHANGELOG.md from git history
# Usage: ./changelog.sh [--since TAG] [--output CHANGELOG.md] [--repo PATH]

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec python3 "$SCRIPT_DIR/changelog.py" "$@"