#!/usr/bin/env bash
#
# install.sh — install destructive-guard into Claude Code. One command:
#
#   bash destructive-guard/install.sh
#
# What it does:
#   1. copies hook.py  →  ~/.claude/hooks/destructive-guard.py  (chmod +x)
#   2. registers a PreToolUse hook (matcher: Bash) in ~/.claude/settings.json
#      — merges with whatever settings already exist, idempotent, safe to
#      re-run, backs up a corrupt settings.json to settings.json.bak
#   3. smoke-tests the installed hook (it must deny `rm -rf`)
#
# Requires: bash 3.2+, python3 (the hook itself is python3 stdlib only).
#
# Undo: delete ~/.claude/hooks/destructive-guard.py and the PreToolUse entry
#       it added to ~/.claude/settings.json.

set -eu

DIR="$(cd "$(dirname "$0")" && pwd)"
HOOKS_DIR="$HOME/.claude/hooks"
SETTINGS="$HOME/.claude/settings.json"
DEST="$HOOKS_DIR/destructive-guard.py"
CMD="\"$DEST\"" # quoted so paths with spaces survive the shell

mkdir -p "$HOOKS_DIR"
cp "$DIR/hook.py" "$DEST"
chmod +x "$DEST"

python3 - "$SETTINGS" "$CMD" <<'PYEOF'
import json
import os
import sys

path, cmd = sys.argv[1], sys.argv[2]

data = {}
if os.path.exists(path):
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except ValueError:
        os.replace(path, path + ".bak")
        print("  note: %s was not valid JSON - backed up to %s.bak" % (path, path))
        data = {}
if not isinstance(data, dict):
    if os.path.exists(path):
        os.replace(path, path + ".bak")
    data = {}

hooks = data.get("hooks")
if not isinstance(hooks, dict):
    hooks = {}
    data["hooks"] = hooks

pre = hooks.get("PreToolUse")
if not isinstance(pre, list):
    pre = []
    hooks["PreToolUse"] = pre

group = None
for g in pre:
    if isinstance(g, dict) and g.get("matcher") == "Bash":
        group = g
        break
if group is None:
    group = {"matcher": "Bash", "hooks": []}
    pre.append(group)

entries = group.get("hooks")
if not isinstance(entries, list):
    entries = []
    group["hooks"] = entries

if not any(isinstance(h, dict) and h.get("command") == cmd for h in entries):
    entries.append({"type": "command", "command": cmd})

with open(path, "w", encoding="utf-8") as fh:
    json.dump(data, fh, indent=2)
    fh.write("\n")
PYEOF

# Smoke test: the installed hook must deny `rm -rf` (log goes to /dev/null).
smoke="$(printf '{"tool_input":{"command":"rm -rf /tmp/destructive-guard-smoke"},"cwd":"%s"}' "$HOME" \
  | DESTRUCTIVE_GUARD_LOG=/dev/null "$DEST" 2>&1 || true)"
case "$smoke" in
  *'"permissionDecision": "deny"'*)
    smoke_msg="ok  - smoke test: installed hook denies rm -rf"
    ;;
  *)
    smoke_msg="WARN: smoke test did not deny - check python3 ($DEST)"
    ;;
esac

echo "destructive-guard installed:"
echo "  hook:   $DEST"
echo "  config: $SETTINGS (PreToolUse, matcher Bash)"
echo "  log:    $HOOKS_DIR/blocked.log"
echo "  $smoke_msg"
echo ""
echo "Start a new Claude Code session to pick it up."