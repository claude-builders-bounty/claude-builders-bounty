#!/usr/bin/env python3
"""Claude Code PreToolUse hook that blocks destructive bash commands."""

from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

BLOCK_RULES: list[tuple[str, re.Pattern[str], str]] = [
    (
        "rm_rf",
        re.compile(
            r"(?:^|[;&|(\s])rm\s+(?:-[a-zA-Z]*r[a-zA-Z]*f[a-zA-Z]*|-[a-zA-Z]*f[a-zA-Z]*r[a-zA-Z]*|(?:--recursive|--force|-r|-f)\s+(?:--recursive|--force|-r|-f))(?:\s|$)",
            re.IGNORECASE,
        ),
        "Recursive forced deletion ('rm -rf') is blocked to prevent irreversible data loss.",
    ),
    (
        "drop_table",
        re.compile(r"\bDROP\s+(?:TABLE|DATABASE)\b", re.IGNORECASE),
        "SQL 'DROP TABLE' / 'DROP DATABASE' statements are blocked.",
    ),
    (
        "git_push_force",
        re.compile(
            r"\bgit\s+push\b(?:\s+[^;&|]+?)?\s+(?:--force|-f|--force-with-lease)(?:\s|=|$)",
            re.IGNORECASE,
        ),
        "Forced git pushes ('git push --force' / '-f') are blocked to protect remote commit history.",
    ),
    (
        "truncate",
        re.compile(r"\bTRUNCATE\s+(?:TABLE\s+)?[a-zA-Z0-9_.\"`]+", re.IGNORECASE),
        "SQL 'TRUNCATE' statements are blocked to prevent bulk table wipes.",
    ),
]

DELETE_FROM_RE = re.compile(r"\bDELETE\s+FROM\s+[a-zA-Z0-9_.\"`]+", re.IGNORECASE)
WHERE_CLAUSE_RE = re.compile(r"\bWHERE\b", re.IGNORECASE)


def check_command(command: str) -> tuple[bool, str, str]:
    cmd = (command or "").strip()
    if not cmd:
        return False, "", ""

    for rule_name, pattern, reason in BLOCK_RULES:
        if pattern.search(cmd):
            return True, rule_name, reason

    for segment in re.split(r"[;&|]+", cmd):
        if DELETE_FROM_RE.search(segment) and not WHERE_CLAUSE_RE.search(segment):
            return (
                True,
                "delete_without_where",
                "SQL 'DELETE FROM' without a 'WHERE' clause is blocked to prevent full-table deletion.",
            )

    return False, "", ""


def log_blocked_attempt(command: str, project_path: str, rule_name: str, log_path: Path | None = None) -> Path:
    target = log_path or Path(os.environ.get("CLAUDE_BLOCKED_LOG", str(Path.home() / ".claude" / "hooks" / "blocked.log")))
    target.parent.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
    safe_cmd = " ".join(command.splitlines())
    entry = f"{ts} | project={project_path} | rule={rule_name} | command={safe_cmd}\n"
    with target.open("a", encoding="utf-8") as fh:
        fh.write(entry)
    return target


def main(stdin_text: str | None = None, log_path: Path | None = None) -> int:
    raw = sys.stdin.read() if stdin_text is None else stdin_text
    if not raw.strip():
        return 0

    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return 0

    tool_name = str(payload.get("tool_name") or "")
    if tool_name and tool_name.lower() != "bash":
        return 0

    tool_input = payload.get("tool_input") or {}
    command = str(tool_input.get("command") or "")
    project_path = str(payload.get("cwd") or os.getcwd())

    blocked, rule_name, reason = check_command(command)
    if not blocked:
        return 0

    log_blocked_attempt(command=command, project_path=project_path, rule_name=rule_name, log_path=log_path)
    message = f"BLOCKED [{rule_name}]: {reason} Attempted command: `{command}`"
    print(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "deny",
                    "permissionDecisionReason": message,
                }
            }
        )
    )
    print(message, file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
