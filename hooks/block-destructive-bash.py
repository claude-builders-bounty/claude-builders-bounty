#!/usr/bin/env python3
"""
Claude Code pre-tool-use hook: blocks destructive bash commands.

Blocks:
  - rm -rf (recursive forced deletion)
  - DROP TABLE (SQL table destruction)
  - git push --force (forced push)
  - TRUNCATE (SQL table emptying)
  - DELETE FROM without WHERE clause (unqualified deletion)

Logs every blocked attempt to ~/.claude/hooks/blocked.log with:
  - timestamp
  - attempted command
  - project path

Usage:
  1. Copy this file to ~/.claude/hooks/block-destructive-bash
  2. chmod +x ~/.claude/hooks/block-destructive-bash
  3. Add to ~/.claude/settings.json hooks configuration

See README.md for full installation instructions.
"""

import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path


# Patterns that should be blocked
DESTRUCTIVE_PATTERNS = [
    (r"\brm\s+.*\b-r[fF]\b", "rm -rf (recursive forced deletion)"),
    (r"\bDROP\s+TABLE\b", "DROP TABLE (table destruction)"),
    (r"\bgit\s+push\s+.*\b--force\b", "git push --force (forced push)"),
    (r"\bTRUNCATE\b", "TRUNCATE (table emptying)"),
    (r"\bDELETE\s+FROM\b(?!\s+.*\bWHERE\b)", "DELETE FROM without WHERE clause (unqualified deletion)"),
]

LOG_DIR = Path.home() / ".claude" / "hooks"
LOG_FILE = LOG_DIR / "blocked.log"


def log_blocked(command: str, project_path: str) -> None:
    """Append a blocked attempt to the log file."""
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).isoformat()
    log_entry = {
        "timestamp": timestamp,
        "command": command,
        "project_path": project_path,
    }
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(json.dumps(log_entry) + "\n")


def is_destructive(command: str) -> str | None:
    """Check if a command matches any destructive pattern. Returns reason or None."""
    for pattern, reason in DESTRUCTIVE_PATTERNS:
        if re.search(pattern, command, re.IGNORECASE):
            return reason
    return None


def main() -> None:
    """Read hook input from stdin, check for destructive commands, block if found."""
    try:
        input_data = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        # Not valid JSON — pass through unchanged
        sys.exit(0)

    tool_name = input_data.get("tool", "")
    tool_input = input_data.get("toolInput", {})

    # Only check bash commands
    if tool_name != "bash":
        sys.exit(0)

    command = tool_input.get("command", "")
    if not command:
        sys.exit(0)

    # Check for destructive patterns
    reason = is_destructive(command)
    if reason:
        project_path = tool_input.get("cwd", "") or os.getcwd()
        log_blocked(command, project_path)

        # Output a blocking response
        response = {
            "decision": "block",
            "reason": (
                f"🚫 Blocked destructive command: {reason}\n"
                f"Command: {command}\n"
                f"This command has been logged to ~/.claude/hooks/blocked.log\n"
                f"If this was intentional, modify the command to avoid the blocked pattern."
            ),
        }
        print(json.dumps(response))
        sys.exit(0)

    # Not destructive — allow
    sys.exit(0)


if __name__ == "__main__":
    main()