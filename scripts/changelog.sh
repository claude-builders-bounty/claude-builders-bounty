#!/usr/bin/env bash
# Compatibility entry point retained from the original bounty submission.
set -euo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
exec bash "$SCRIPT_DIR/../skills/generate-changelog/changelog.sh" "$@"
