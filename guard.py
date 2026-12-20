#!/usr/bin/env python3
"""Claude Code PreToolUse hook: blocks destructive bash commands.

Reads the hook payload from stdin (JSON), inspects tool_input.command and exits
with code 2 to block, printing the reason on stderr/stdout so Claude can adapt.

Install (2 commands):
  mkdir -p ~/.claude/hooks && curl -fsSL <raw-url>/guard.py -o ~/.claude/hooks/guard.py && chmod +x ~/.claude/hooks/guard.py
  # then register it in ~/.claude/settings.json under hooks.PreToolUse (see README)
"""
import json
import os
import re
import sys
import time
from pathlib import Path

LOG = Path.home() / ".claude" / "hooks" / "blocked.log"

# (regex, label, human hint)
RULES = [
    (re.compile(r"\brm\s+(-[a-zA-Z]*\s+)*-?[a-zA-Z]*r[a-zA-Z]*f|\brm\s+-[a-zA-Z]*f[a-zA-Z]*r", re.I),
     "rm -rf", "Use `rm -r` or target a subpath; -rf wipes without recovery."),
    (re.compile(r"\bgit\s+push\b.*(?:--force(?!-with-lease)|\s-f\b)", re.I),
     "git push --force", "Prefer `--force-with-lease` so a teammate's commit is not silently lost."),
    (re.compile(r"\bDROP\s+TABLE\b", re.I),
     "DROP TABLE", "Data disappears. Confirm a backup/migration exists."),
    (re.compile(r"\bTRUNCATE\b", re.I),
     "TRUNCATE", "Fast delete, no rollback in most engines."),
]

DELETE_FROM = re.compile(r"\bDELETE\s+FROM\b(.*)", re.I | re.S)


def check(cmd: str):
    """Return (label, hint) when the command must be blocked, else None."""
    for rx, label, hint in RULES:
        if rx.search(cmd):
            return label, hint
    m = DELETE_FROM.search(cmd)
    if m and not re.search(r"\bWHERE\b", m.group(1), re.I):
        return "DELETE FROM without WHERE", "Deletes every row. Add a WHERE clause or accept the full wipe."
    return None


def log(entry: dict):
    try:
        LOG.parent.mkdir(parents=True, exist_ok=True)
        with LOG.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except OSError:
        pass


def main():
    try:
        payload = json.load(sys.stdin)
    except Exception:
        sys.exit(0)  # never break normal flow on bad input

    cmd = (payload.get("tool_input") or {}).get("command") or ""
    if not cmd.strip():
        sys.exit(0)

    hit = check(cmd)
    if not hit:
        sys.exit(0)

    label, hint = hit
    log({
        "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "pattern": label,
        "command": cmd,
        "cwd": payload.get("cwd") or os.getcwd(),
    })
    print(f"Blocked by guard.py: matched `{label}`.\n{hint}\nCommand: {cmd}")
    sys.exit(2)


if __name__ == "__main__":
    main()
