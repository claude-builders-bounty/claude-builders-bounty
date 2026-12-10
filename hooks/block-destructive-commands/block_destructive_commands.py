#!/usr/bin/env python3
"""
Claude Code PreToolUse hook: block destructive bash commands.

Reads the PreToolUse JSON payload from stdin, inspects the Bash
command, and exits 2 (blocking the tool call) when the command
matches a destructive pattern. Safe commands, non-Bash tools, and
malformed input exit 0 so the tool call proceeds.

Install: copy this file to `~/.claude/hooks/` (or anywhere on your
PATH) and register it in `~/.claude/settings.json`:

    {
      "hooks": {
        "PreToolUse": [
          {
            "matcher": "Bash",
            "hooks": [
              {
                "type": "command",
                "command": "python3 $HOME/.claude/hooks/block_destructive_commands.py"
              }
            ]
          }
        ]
      }
    }

Blocked commands are appended to `~/.claude/hooks/blocked.log` as
tab-separated rows: timestamp, matched rule, project directory,
command.
"""

from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

LOG_PATH = Path.home() / ".claude" / "hooks" / "blocked.log"


def _rules():
    """Destructive-command patterns, in the order they are checked."""
    return [
        (
            "rm -rf",
            re.compile(
                r"(?:^|[;&|(]|\|\||&&)\s*(?:sudo\s+)?rm\b[^\n;|&]*"
                r"(?:-\w*r\w*f|-\w*f\w*r"
                r"|-r\w*\s+[^\n;|&]*-f|-f\w*\s+[^\n;|&]*-r"
                r"|--recursive[^\n;|&]*(?:-f|--force)"
                r"|--force[^\n;|&]*(?:-r|--recursive))",
                re.IGNORECASE,
            ),
            "`rm -rf` recursively force-deletes files and is irreversible.",
        ),
        (
            "git push --force",
            re.compile(
                r"\bgit\s+push\b[^\n]*(--force(?!-with-lease)\b|\s-f\b)",
                re.IGNORECASE,
            ),
            "`git push --force` can overwrite remote history. Use "
            "`--force-with-lease` if you must force-push.",
        ),
        (
            "DROP TABLE",
            re.compile(r"\bDROP\s+TABLE\b", re.IGNORECASE),
            "`DROP TABLE` permanently deletes a database table.",
        ),
        (
            "TRUNCATE",
            re.compile(r"\bTRUNCATE\b", re.IGNORECASE),
            "`TRUNCATE` removes all rows from a table and cannot be rolled "
            "back easily.",
        ),
        (
            "DELETE FROM without WHERE",
            re.compile(
                r"\bDELETE\s+FROM\b(?:(?!\bWHERE\b)[^;])*(?:;|$)",
                re.IGNORECASE,
            ),
            "`DELETE FROM` without a `WHERE` clause deletes every row in the "
            "table.",
        ),
    ]


RULES = _rules()


def extract_command(payload: dict) -> str:
    """Pull the Bash command out of a PreToolUse payload.

    Claude Code sends the command as ``tool_input.command``. Other
    payload shapes are tolerated so a missing/renamed field never
    blocks a tool call by accident.
    """
    tool_input = (
        payload.get("tool_input")
        or payload.get("toolInput")
        or payload.get("input")
        or {}
    )
    if isinstance(tool_input, dict):
        cmd = tool_input.get("command", "")
        return cmd if isinstance(cmd, str) else ""
    return ""


def tool_name(payload: dict) -> str:
    return str(payload.get("tool_name") or payload.get("toolName") or "")


def match_rule(command: str):
    """Return ``(name, reason)`` for the first rule that matches."""
    for name, pattern, why in RULES:
        if pattern.search(command):
            return name, why
    return None


def log_blocked(command: str, rule_name: str) -> None:
    """Append a blocked command to the audit log. Never raise."""
    try:
        LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
        project = os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()
        line = f"{stamp}\t{rule_name}\t{project}\t{command}\n"
        with LOG_PATH.open("a", encoding="utf-8") as fh:
            fh.write(line)
    except Exception:
        pass


def main() -> int:
    raw = sys.stdin.read()
    if not raw.strip():
        return 0
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return 0
    # Only Bash commands are in scope; every other tool proceeds.
    if tool_name(payload).lower() not in ("bash", ""):
        return 0
    command = extract_command(payload)
    if not command.strip():
        return 0
    hit = match_rule(command)
    if hit is None:
        return 0
    rule_name, why = hit
    log_blocked(command, rule_name)
    sys.stderr.write(
        "BLOCKED by block-destructive-commands hook.\n"
        f"Reason: {why}\n"
        f"Matched rule: {rule_name}\n"
        "If this is intentional, run it manually outside Claude Code, or "
        "narrow the command (e.g. add a WHERE clause, use "
        "--force-with-lease, or target a specific path).\n"
    )
    return 2


if __name__ == "__main__":
    sys.exit(main())
