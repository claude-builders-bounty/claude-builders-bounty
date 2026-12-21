#!/usr/bin/env python3
"""Claude Code PreToolUse hook: block destructive bash commands.

Reads the hook payload as JSON on stdin (Claude Code passes
{"tool_name": "Bash", "tool_input": {"command": "..."}}), checks the command
against a set of destructive patterns, and:

  * if the command is destructive -> prints a clear explanation to stderr,
    appends a line to ~/.claude/hooks/blocked.log and exits with code 2
    (Claude Code treats exit code 2 as "block the tool call").
  * otherwise -> exits 0 silently, so normal commands pass through untouched.

Install: see README.md (2 commands).
"""
import json
import os
import re
import sys
from datetime import datetime, timezone

LOG_PATH = os.path.expanduser("~/.claude/hooks/blocked.log")

# Each entry: (label, compiled regex, human explanation)
PATTERNS = [
    ("rm -rf",
     re.compile(r"\brm\s+(-[a-zA-Z]*r[a-zA-Z]*f|-[a-zA-Z]*f[a-zA-Z]*r)\b|\brm\s+-rf\b"),
     "recursive force-delete of files/directories"),
    ("DROP TABLE",
     re.compile(r"\bDROP\s+TABLE\b", re.IGNORECASE),
     "dropping a database table"),
    ("TRUNCATE",
     re.compile(r"\bTRUNCATE\b", re.IGNORECASE),
     "truncating a database table (deletes all rows)"),
    ("git push --force",
     re.compile(r"\bgit\s+push\b[^\n]*--force\b|\bgit\s+push\b[^\n]*\s-f(\s|$)"),
     "force-pushing, which can overwrite remote history"),
    ("DELETE FROM without WHERE",
     re.compile(r"\bDELETE\s+FROM\b(?![^\n;]*\bWHERE\b)", re.IGNORECASE),
     "DELETE FROM without a WHERE clause (deletes every row)"),
]


def find_match(command: str):
    for label, rx, why in PATTERNS:
        if rx.search(command):
            return label, why
    return None


def log_block(command: str, label: str) -> None:
    try:
        os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
        ts = datetime.now(timezone.utc).isoformat()
        with open(LOG_PATH, "a", encoding="utf-8") as fh:
            fh.write(f"{ts}\t{label}\t{os.getcwd()}\t{command}\n")
    except OSError:
        pass  # never let logging break the hook


def main() -> int:
    raw = sys.stdin.read()
    try:
        payload = json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError:
        return 0  # not our payload; don't interfere

    tool_name = payload.get("tool_name", "")
    tool_input = payload.get("tool_input", {}) or {}
    command = tool_input.get("command", "") if isinstance(tool_input, dict) else ""

    if tool_name != "Bash" or not command:
        return 0

    hit = find_match(command)
    if hit:
        label, why = hit
        log_block(command, label)
        sys.stderr.write(
            f"⛔ Blocked destructive command ({label}): {why}.\n"
            f"   Command: {command}\n"
            f"   If this is intentional, run it yourself outside Claude Code.\n"
        )
        return 2  # exit code 2 = block the tool call in Claude Code
    return 0


if __name__ == "__main__":
    sys.exit(main())
