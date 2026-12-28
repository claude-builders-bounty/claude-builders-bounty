#!/usr/bin/env bash
set -euo pipefail

TASK="${1:-}"
if [ -z "$TASK" ]; then
  echo "ERROR: missing task prompt" >&2
  exit 1
fi

if command -v claude >/dev/null 2>&1; then
  claude -p "$TASK"
else
  echo "DRY_RUN_OK: claude CLI not installed; validated task prompt."
fi
