#!/usr/bin/env python3
"""Claude Code `pre-tool-use` hook: block destructive bash commands.

Implements claude-builders-bounty/claude-builders-bounty#3:
  "[BOUNTY $100] HOOK: Pre-tool-use hook that blocks destructive bash commands"

Behaviour
---------
* Reads the Claude Code hook payload (JSON) from stdin.
* When the tool is `bash`, inspects `tool_input.command`.
* Blocks (exit 1) any command matching a destructive pattern:
    - `rm -rf`
    - `DROP TABLE`
    - `git push --force`
    - `TRUNCATE`
    - `DELETE FROM` without a `WHERE` clause
* Writes every blocked attempt to `~/.claude/hooks/blocked.log`
  with: UTC timestamp, pattern name, attempted command, project path.
* Prints a clear block message to stderr.
* Allows every non-matching command (exit 0), so normal work is not
  interfered with.

Install (2 commands)
--------------------
    mkdir -p ~/.claude/hooks
    cp pre_tool_use_hook.py ~/.claude/hooks/pre_tool_use_hook.py && chmod +x ~/.claude/hooks/pre_tool_use_hook.py

Then add to your Claude Code settings (`~/.claude/settings.json`):
    {
      "hooks": {
        "PreToolUse": [
          { "matcher": "bash", "command": "python3 ~/.claude/hooks/pre_tool_use_hook.py" }
        ]
      }
    }
"""

from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime, timezone

# (compiled pattern, human-readable name). The DELETE FROM entry is handled
# specially below: it only blocks when there is no WHERE clause.
BLOCKED_PATTERNS = [
    (re.compile(r"\brm\s+-rf\b", re.I), "rm -rf"),
    (re.compile(r"\bDROP\s+TABLE\b", re.I), "DROP TABLE"),
    (re.compile(r"\bgit\s+push\s+--force\b", re.I), "git push --force"),
    (re.compile(r"\bTRUNCATE\b", re.I), "TRUNCATE"),
    (re.compile(r"\bDELETE\s+FROM\b", re.I), "DELETE FROM (no WHERE)"),
]

LOG_DIR = os.path.expanduser("~/.claude/hooks")
LOG_FILE = os.path.join(LOG_DIR, "blocked.log")


def _read_payload() -> dict:
    raw = sys.stdin.read()
    try:
        payload = json.loads(raw) if raw.strip() else {}
    except Exception:
        payload = {}
    return payload if isinstance(payload, dict) else {}


def _command(payload: dict) -> str:
    tool_input = payload.get("tool_input")
    if isinstance(tool_input, dict):
        cmd = tool_input.get("command", "")
        return cmd if isinstance(cmd, str) else ""
    return ""


def _block(command: str, project_path: str) -> None:
    os.makedirs(LOG_DIR, exist_ok=True)
    stamp = datetime.now(timezone.utc).isoformat()
    line = "\t".join([stamp, command, project_path]) + "\n"
    with open(LOG_FILE, "a", encoding="utf-8") as fh:
        fh.write(line)
    sys.stderr.write(
        "\n🛡️  Bounty hook: blocked destructive command and logged it.\n"
        f"    Command: {command}\n"
        f"    Logged to: {LOG_FILE}\n"
        "    Rewrite the command to avoid the destructive pattern and retry.\n\n"
    )


def main() -> int:
    payload = _read_payload()
    tool = payload.get("tool", "")
    command = _command(payload)
    project_path = (
        payload.get("cwd")
        or payload.get("workspace")
        or os.getcwd()
    )

    if tool == "bash" and command:
        for rx, name in BLOCKED_PATTERNS:
            if not rx.search(command):
                continue
            # DELETE FROM is only destructive without a WHERE clause.
            if name.startswith("DELETE FROM") and re.search(r"\bWHERE\b", command, re.I):
                continue
            _block(command, str(project_path))
            return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
