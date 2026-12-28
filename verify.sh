#!/usr/bin/env bash
set -euo pipefail
ROOT="/opt/algora-agent/drafts/issue3"
python3 -m py_compile "$ROOT/hooks/pre_tool_use.py" "$ROOT/tests/test_hook.py"
python3 "$ROOT/tests/test_hook.py"
test -s "$ROOT/README.md"
echo "VERIFY_ALL_GREEN"
