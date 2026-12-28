#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
python3 "$ROOT/tests/test_workflow.py"
find "$ROOT" -type d -name "__pycache__" -exec rm -rf {} +
find "$ROOT" -type f -name "*.pyc" -exec rm -f {} +
echo "VERIFY_ALL_GREEN"
