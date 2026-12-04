#!/usr/bin/env python3
"""Claude Code pre-tool-use hook: block destructive bash commands.

Reads the Claude Code hook JSON payload from stdin. If the Bash tool is about
to run a command matching a destructive pattern, prints a clear explanation to
stderr, appends a record to ~/.claude/hooks/blocked.log, and exits with status 2
(which Claude Code interprets as "block and show the message to the model").

Normal commands are allowed through (exit 0) without any output.
"""
import json
import os
import re
import sys
from datetime import datetime, timezone

LOG_PATH = os.path.expanduser("~/.claude/hooks/blocked.log")

# Each entry: (human label, compiled regex). Matched against the full command
# string (case-insensitive). Patterns are conservative: they only fire on the
# clearly destructive forms listed in the issue.
PATTERNS = [
    ("rm -rf (recursive force delete)", re.compile(r"\brm\s+-[a-zA-Z]*r[a-zA-Z]*f|rm\s+-[a-zA-Z]*f[a-zA-Z]*r\b", re.IGNORECASE)),
    ("rm -rf (recursive force delete)", re.compile(r"\brm\s+--recursive\s+--force|\brm\s+--force\s+--recursive", re.IGNORECASE)),
    ("DROP TABLE", re.compile(r"\bDROP\s+TABLE\b", re.IGNORECASE)),
    ("TRUNCATE", re.compile(r"\bTRUNCATE\b", re.IGNORECASE)),
    ("DELETE FROM without WHERE", re.compile(r"\bDELETE\s+FROM\b(?![\s\S]*\bWHERE\b)", re.IGNORECASE)),
    ("git push --force", re.compile(r"\bgit\s+push\b[^\n]*--force\b", re.IGNORECASE)),
    ("git push -f", re.compile(r"\bgit\s+push\b[^\n]*(?:^|\s)-f(?:\s|$)", re.IGNORECASE)),
]


def blocked_reason(command: str):
    for label, regex in PATTERNS:
        if regex.search(command):
            return label
    return None


def log_blocked(command: str, project: str, reason: str) -> None:
    try:
        os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
        with open(LOG_PATH, "a", encoding="utf-8") as fh:
            fh.write(
                f"{datetime.now(timezone.utc).isoformat()}  "
                f"project={project or '-'}  "
                f"reason={reason}  "
                f"command={command!r}\n"
            )
    except OSError:
        # Logging must never crash the hook or block the allow path.
        pass


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        # No/invalid payload: do not block.
        return 0

    if payload.get("tool_name") != "Bash":
        return 0

    tool_input = payload.get("tool_input") or {}
    command = tool_input.get("command") or ""
    if not isinstance(command, str) or not command.strip():
        return 0

    project = payload.get("cwd") or os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()

    reason = blocked_reason(command)
    if reason is None:
        return 0

    log_blocked(command, project, reason)
    sys.stderr.write(
        f"[block-destructive-bash] Blocked: {reason}.\n"
        f"  Command: {command}\n"
        f"  This command can destroy data or rewrite shared history. "
        f"Re-run it manually outside Claude Code if you are sure.\n"
    )
    return 2


if __name__ == "__main__":
    sys.exit(main())
