#!/usr/bin/env python3
"""
Claude Code PreToolUse Hook — Block Destructive Bash Commands (Issue #3)
Intercepts dangerous shell/SQL commands before execution, logs every blocked
attempt to ~/.claude/hooks/blocked.log (timestamp | project_path | command),
and returns a clear block reason to Claude Code without affecting safe commands.
"""
import datetime
import json
import os
import re
import sys
from pathlib import Path

LOG_PATH = Path.home() / ".claude" / "hooks" / "blocked.log"

RULES = [
    (r"\brm\s+(-[A-Za-z]*r[A-Za-z]*f|-[A-Za-z]*f[A-Za-z]*r|--recursive\s+--force|--no-preserve-root)\b", "Destructive recursive force-delete (`rm -rf`) is prohibited."),
    (r"\bgit\s+push\b[^\n;|&]*(--force\b|-f\b|--force-with-lease\b)", "Force-pushing (`git push --force`) can overwrite remote history."),
    (r"\bDROP\s+(TABLE|DATABASE|SCHEMA)\b", "SQL `DROP TABLE/DATABASE` statement is blocked."),
    (r"\bTRUNCATE\s+(TABLE\s+)?[A-Za-z0-9_.`\"']+", "SQL `TRUNCATE` statement is blocked."),
]

DELETE_STMT = re.compile(r"\bDELETE\s+FROM\s+[A-Za-z0-9_.`\"']+([^;\n]*)", re.IGNORECASE)


def inspect_command(cmd: str) -> tuple[bool, str]:
    for pattern, reason in RULES:
        if re.search(pattern, cmd, re.IGNORECASE):
            return False, reason
    for m in DELETE_STMT.finditer(cmd):
        if not re.search(r"\bWHERE\b", m.group(1), re.IGNORECASE):
            return False, "Unscoped SQL `DELETE FROM` without a `WHERE` clause is blocked."
    return True, ""


def log_blocked(cmd: str, project_path: str) -> None:
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    ts = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    with open(LOG_PATH, "a", encoding="utf-8") as fh:
        fh.write(f"{ts} | project={project_path} | command={cmd!r}\n")


def main() -> int:
    raw = sys.stdin.read().strip()
    payload = json.loads(raw) if raw else {}
    tool_name = payload.get("tool_name") or payload.get("tool") or "Bash"
    if str(tool_name).lower() not in ("bash", "shell", ""):
        return 0

    tool_input = payload.get("tool_input") or payload.get("input") or {}
    cmd = tool_input.get("command", "") if isinstance(tool_input, dict) else str(tool_input)
    project_path = payload.get("cwd") or os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()

    allowed, reason = inspect_command(cmd)
    if not allowed:
        log_blocked(cmd, project_path)
        msg = f"[BLOCKED BY PRE-TOOL-USE HOOK] {reason} Command: `{cmd}`"
        sys.stderr.write(msg + "\n")
        sys.stdout.write(json.dumps({
            "decision": "block",
            "reason": msg,
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": msg,
            },
        }) + "\n")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
