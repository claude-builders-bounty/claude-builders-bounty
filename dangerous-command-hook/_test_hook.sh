#!/usr/bin/env bash
# Local test harness for block-dangerous.sh (not part of the submission).
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
export HOME="/tmp/hooktest"
rm -rf "$HOME"; mkdir -p "$HOME"

run_case() {
  local cmd="$1"
  echo "=== CASE: $cmd"
  printf '{"tool_input":{"command":"%s"},"cwd":"/my/project","hook_event_name":"PreToolUse"}' "$cmd" \
    | bash "$HERE/block-dangerous.sh"
  echo "exit=$?"
}

run_case 'rm -rf /'
run_case 'rm -fr ./build'
run_case 'DROP TABLE users'
run_case 'TRUNCATE TABLE orders'
run_case 'DELETE FROM users'
run_case 'git push --force origin main'
run_case 'git push -f origin main'
run_case 'ls -la'
run_case 'git push origin main'
run_case 'rm -r build'
run_case 'DELETE FROM users WHERE id = 5'
run_case 'git push --force-with-lease origin main'

echo '--- blocked.log ---'
cat "$HOME/.claude/hooks/blocked.log"
