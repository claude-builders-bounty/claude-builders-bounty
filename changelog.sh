#!/usr/bin/env bash
set -euo pipefail
# Run in the target repository. No network or checkout changes.
exec python3 "$(dirname "$0")/changelog.py" "$@"
