#!/usr/bin/env python3
"""Claude Code pre-tool-use hook: blocks destructive bash commands.

Install: copy to ~/.claude/hooks/pre_tool_use.py and register in ~/.claude/hooks.json:
  {"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "python3 ~/.claude/hooks/pre_tool_use.py"}]}]}}
"""
import json
import os
import re
import sys
from datetime import datetime, timezone

HOOK_DIR = os.path.expanduser("~/.claude/hooks")
LOG_FILE = os.path.join(HOOK_DIR, "blocked.log")

# (pattern, reason) — matched case-insensitively against the command string
BLOCK_RULES = [
    (r"\brm\s+-[a-zA-Z]*r[a-zA-Z]*f[a-zA-Z]*\b|\brm\s+-[a-zA-Z]*f[a-zA-Z]*r[a-zA-Z]*\b", "rm -rf / rm -fr can delete a whole tree irreversibly"),
    (r"\bDROP\s+TABLE\b", "DROP TABLE destroys a table and its data"),
    (r"\bgit\s+push\s+--force\b|\bgit\s+push\s+-f\b", "git push --force rewrites remote history"),
    (r"\bTRUNCATE\b", "TRUNCATE deletes all rows from a table"),
    (r"\bDELETE\s+FROM\b(?!.*\bWHERE\b)", "DELETE FROM without a WHERE clause removes every row"),
]


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except Exception:
        payload = {}
    command = payload.get("tool_input", {}).get("command", "") or ""
    project = payload.get("cwd", os.getcwd())

    for pattern, reason in BLOCK_RULES:
        if re.search(pattern, command, re.IGNORECASE):
            os.makedirs(HOOK_DIR, exist_ok=True)
            ts = datetime.now(timezone.utc).isoformat()
            with open(LOG_FILE, "a") as f:
                f.write(f"{ts}\t{command}\t{project}\n")
            print(
                f"BLOCKED by pre-tool-use hook: {reason}.\n"
                f"Command: {command}\n"
                "If this is intentional, run it outside the agent or adjust the rule.",
                file=sys.stderr,
            )
            # exit code 2 = block the tool call and show stderr to the model
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
