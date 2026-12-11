#!/usr/bin/env python3
"""
Claude Code PreToolUse hook: block destructive bash commands.

Bounty: claude-builders-bounty#3 ($100)
Blocks: rm -rf, DROP TABLE, git push --force, TRUNCATE, DELETE FROM (no WHERE)
Logs every blocked attempt with timestamp, attempted command, and project path.
Exits 2 to block the tool call and show the reason to Claude. Does not interfere
with normal bash commands.

Log location (first that applies):
  1. $CLAUDE_HOOK_BLOCK_LOG env var (if set)
  2. ~/.claude/hooks/blocked.log (default)
If the log directory cannot be created or written, the hook still blocks/allows
correctly — logging is best-effort and never breaks the safety decision.
"""

import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path


def log_path() -> Path:
    """Resolve the log file path, honouring CLAUDE_HOOK_BLOCK_LOG."""
    override = os.environ.get("CLAUDE_HOOK_BLOCK_LOG")
    if override:
        return Path(override).expanduser()
    return Path.home() / ".claude" / "hooks" / "blocked.log"


def log_blocked(command: str, reason: str, project_path: str) -> None:
    """Append a blocked attempt to the log file. Best-effort: never raises."""
    try:
        path = log_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now(timezone.utc).isoformat()
        entry = (
            f"[{timestamp}] BLOCKED: {reason}\n"
            f"  command: {command}\n"
            f"  project: {project_path}\n"
            f"{'-' * 60}\n"
        )
        with path.open("a", encoding="utf-8") as fh:
            fh.write(entry)
    except OSError:
        # Logging is best-effort; a failure here must not change the decision.
        pass


def normalize(command: str) -> str:
    """Collapse whitespace and lowercase for pattern matching."""
    return " ".join(command.lower().split())


# Each entry: (compiled pattern, human-readable reason).
DESTRUCTIVE_PATTERNS = [
    (re.compile(r"\brm\s+(-[a-z]*\s+)*-[a-z]*[rf][a-z]*\s+"), "rm recursive/force deletion"),
    (re.compile(r"\brm\s+--recursive\b"), "rm --recursive deletion"),
    (re.compile(r"\brm\s+--force\b"), "rm --force deletion"),
    (re.compile(r"\bdrop\s+table\b"), "DROP TABLE statement"),
    (re.compile(r"\btruncate\s+(table\s+)?"), "TRUNCATE statement"),
    (re.compile(r"\bgit\s+push\b.*(--force\b|-f\b|--force-with-lease\b)"), "git push --force"),
]

DELETE_FROM_RE = re.compile(r"\bdelete\s+from\b")
WHERE_RE = re.compile(r"\bwhere\b")


def find_destructive(command: str):
    """Return (reason, matched_text) for the first destructive pattern hit, else None."""
    normalized = normalize(command)

    for pattern, reason in DESTRUCTIVE_PATTERNS:
        match = pattern.search(normalized)
        if match:
            return reason, match.group(0).strip()

    if DELETE_FROM_RE.search(normalized) and not WHERE_RE.search(normalized):
        return "DELETE FROM without a WHERE clause", "DELETE FROM"

    return None


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        return 0

    tool_name = payload.get("tool_name", "")
    tool_input = payload.get("tool_input", {}) or {}

    if tool_name != "Bash":
        return 0

    command = tool_input.get("command", "")
    if not command or not command.strip():
        return 0

    hit = find_destructive(command)
    if hit is None:
        return 0

    reason, matched = hit
    project_path = payload.get("cwd") or os.environ.get("CLAUDE_PROJECT_DIR") or "unknown"

    log_blocked(command, reason, project_path)

    sys.stderr.write(
        "BLOCKED by pre-tool-use safety hook: {reason}\n"
        "Matched pattern: {matched}\n"
        "Command: {command}\n\n"
        "This command was blocked because it can cause irreversible data loss.\n"
        "If you truly intend to run it, run it yourself outside of Claude Code.\n".format(
            reason=reason, matched=matched, command=command
        )
    )
    return 2


if __name__ == "__main__":
    sys.exit(main())
