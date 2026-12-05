#!/usr/bin/env python3
"""Claude Code pre-tool-use hook: block destructive bash commands.

Reads the tool invocation JSON from stdin. If the tool is Bash and its command
matches a dangerous pattern, the hook blocks execution, logs the attempt to
~/.claude/hooks/blocked.log, and emits a JSON decision. Otherwise it allows.
"""
import json
import os
import re
import sys
from datetime import datetime, timezone

LOG_PATH = os.path.expanduser("~/.claude/hooks/blocked.log")

# Patterns that are always blocked. Each is matched case-insensitively.
DANGEROUS_PATTERNS = [
    # SQL destructive statements
    (re.compile(r"\bDROP\s+TABLE\b", re.IGNORECASE), "DROP TABLE"),
    (re.compile(r"\bTRUNCATE\b", re.IGNORECASE), "TRUNCATE"),
    (re.compile(r"\bDELETE\s+FROM\b(?![\s\S]*\bWHERE\b)", re.IGNORECASE | re.DOTALL), "DELETE FROM without WHERE"),
    # Force push
    (re.compile(r"\bgit\s+push\b[^|;&]*--force\b", re.IGNORECASE), "git push --force"),
    (re.compile(r"\bgit\s+push\b[^|;&]*-f\b", re.IGNORECASE), "git push -f"),
]


def is_destructive_rm(command):
    """Detect rm with both recursive (-r/-R) and force (-f) flags."""
    # rm must be an actual command, not an argument to echo/grep/etc.
    if not re.search(r"(^|[;&|\n])\s*(sudo\s+)?rm\b", command, re.IGNORECASE):
        return False
    m = re.search(r"(^|[;&|\n])\s*((sudo\s+)?rm\b.*)", command, re.IGNORECASE)
    segment = m.group(2) if m else command
    if not re.search(r"\brm\b", segment, re.IGNORECASE):
        return False
    has_r = bool(re.search(r"(?:^|\s)-[a-zA-Z]*[rR]", segment)) or " -r " in (" " + segment.lower() + " ") or " -R " in (" " + segment + " ")
    has_f = bool(re.search(r"(?:^|\s)-[a-zA-Z]*f", segment)) or " -f " in (" " + segment.lower() + " ")
    return has_r and has_f


def allow():
    print(json.dumps({"hookSpecificOutput": {"permissionDecision": "allow"}}))
    sys.exit(0)


def block(reason, command):
    os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
    project = os.getcwd()
    ts = datetime.now(timezone.utc).isoformat()
    with open(LOG_PATH, "a", encoding="utf-8") as f:
        f.write(f"{ts}\t{project}\t{command!r}\t{reason}\n")
    msg = (
        f"Blocked by pre-tool-use hook: {reason}. "
        f"This command can destroy data or history. "
        f"Review it manually if you really intend to run it."
    )
    print(json.dumps({
        "hookSpecificOutput": {
            "permissionDecision": "deny",
            "permissionDecisionReason": msg,
        }
    }))
    sys.exit(0)


def main():
    try:
        raw = sys.stdin.read()
    except Exception:
        allow()
        return
    if not raw.strip():
        allow()
        return
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        allow()
        return

    tool_name = data.get("tool_name") or data.get("tool") or ""
    if tool_name != "Bash":
        allow()
        return

    tool_input = data.get("tool_input") or data.get("input") or {}
    command = tool_input.get("command", "") if isinstance(tool_input, dict) else ""
    if not command:
        allow()
        return

    if is_destructive_rm(command):
        block("rm -rf (recursive force delete)", command)
        return

    for pattern, reason in DANGEROUS_PATTERNS:
        if pattern.search(command):
            block(reason, command)
            return

    allow()


if __name__ == "__main__":
    main()
