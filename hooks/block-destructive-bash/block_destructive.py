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
    (re.compile(r"\bDELETE\s+FROM\b(?![^;]*\bWHERE\b)", re.IGNORECASE), "DELETE FROM without WHERE"),
    # Force push (but allow the safer --force-with-lease)
    (re.compile(r"\bgit\s+push\b[^|;&]*--force\b(?!-with-lease)", re.IGNORECASE), "git push --force"),
    (re.compile(r"\bgit\s+push\b[^|;&]*-f\b", re.IGNORECASE), "git push -f"),
]


def _rm_segment(command):
    """Extract the rm invocation segment, or None if rm is not a command."""
    m = re.search(r"(^|[;&|\n])\s*(sudo\s+)?rm\b(.*)", command, re.IGNORECASE | re.DOTALL)
    if not m:
        return None
    return (m.group(2) or "") + "rm" + m.group(3)


def _has_flag(segment, short, long_name):
    low = segment.lower()
    letter = short.lstrip("-").lower()
    for m in re.finditer(r"(?:^|\s)(-[a-zA-Z]+)", segment):
        group = m.group(1).lower().lstrip("-")
        if letter in group:
            return True
    if " " + short.lower() + " " in (" " + low + " "):
        return True
    if long_name and re.search(r"(?:^|\s)" + re.escape(long_name) + r"(?:\s|$|=)", low):
        return True
    return False


def is_destructive_rm(command):
    """Detect rm with both recursive and force (short or long options)."""
    # Unwrap common wrappers (bash -c "...", sh -c '...', eval, sudo).
    candidates = [command]
    for wrapper in ("bash -c", "sh -c", "zsh -c", "eval"):
        for m in re.finditer(r"" + re.escape(wrapper) + r"\s+[\"']([^\"']+)[\"']", command, re.IGNORECASE):
            candidates.append(m.group(1))
    for cand in candidates:
        seg = _rm_segment(cand)
        if seg is None:
            continue
        if _has_flag(seg, "-r", "--recursive") and _has_flag(seg, "-f", "--force"):
            return True
        if _has_flag(seg, "-R", "--recursive") and _has_flag(seg, "-f", "--force"):
            return True
    return False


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

    # Build candidate command strings (unwrap common wrappers).
    candidates = [command]
    for wrapper in ("bash -c", "sh -c", "zsh -c", "eval"):
        for m in re.finditer(re.escape(wrapper) + r"\s+[\"']([^\"']+)[\"']", command, re.IGNORECASE):
            candidates.append(m.group(1))

    for cand in candidates:
        if is_destructive_rm(cand):
            block("rm -rf (recursive force delete)", command)
            return
    for cand in candidates:
        for pattern, reason in DANGEROUS_PATTERNS:
            if pattern.search(cand):
                block(reason, command)
                return

    allow()


if __name__ == "__main__":
    main()
