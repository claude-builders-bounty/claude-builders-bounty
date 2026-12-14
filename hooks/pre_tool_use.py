#!/usr/bin/env python3
"""Claude Code PreToolUse hook: block destructive bash commands before they run."""
from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

_override = os.environ.get("CLAUDE_HOOK_LOG_DIR")
if _override:
    LOG_DIR = Path(_override)
else:
    try:
        _home = Path.home()
    except RuntimeError:
        _home = Path(os.environ.get("USERPROFILE") or os.environ.get("HOME") or ".")
    LOG_DIR = _home / ".claude" / "hooks"

LOG_FILE = LOG_DIR / "blocked.log"
CONFIG_FILE = Path(__file__).resolve().parent / "guard_config.json"

# (regex, human reason)
_PATTERNS = [
    (r"\brm\b", "rm"),
    (r"\bDROP\s+(?:TABLE|DATABASE|SCHEMA|INDEX)\b", "DROP statement"),
    (r"\bTRUNCATE(?:\s+TABLE)?\b", "TRUNCATE statement"),
    (r"\bDELETE\s+FROM\b(?![^;]*\bWHERE\b)", "DELETE without WHERE clause"),
    (r"\bgit\s+push\b[^\n]*--force(?!-with-lease)\b", "git push --force"),
    (r"\bgit\s+push\b[^\n]*\s-[a-zA-Z]*f\b", "git push -f"),
    (r"\bgit\s+push\b[^\n]*--force-with-lease\b", "git push --force-with-lease"),
    (r"\bgit\s+reset\s+--hard\b", "git reset --hard"),
    (r"\bchmod\s+(?:-[a-zA-Z]+\s+)*777\b", "chmod 777"),
    (r"\bdd\s+if=/dev/(?:zero|urandom)\s+of=/dev/[a-zA-Z]+", "raw disk write via dd"),
    (r":\(\)\s*\{\s*:\|:&\s*\};:", "fork bomb"),
]


def _rm_is_destructive(command: str) -> bool:
    """True only for recursive AND forced rm calls."""
    for segment in re.split(r"[;&|]{1,2}|\n", command):
        tokens = segment.split()
        try:
            i = [t.lower() for t in tokens].index("rm")
        except ValueError:
            continue
        flags = "".join(t.lstrip("-") for t in tokens[i + 1:] if t.startswith("-"))
        if "r" in flags.lower() and "f" in flags.lower():
            return True
        if "--recursive" in tokens and "--force" in tokens:
            return True
        if "--no-preserve-root" in tokens:
            return True
    return False


def check(command: str):
    if _rm_is_destructive(command):
        return True, "recursive force delete (rm -rf)"
    for pattern, reason in _PATTERNS:
        if reason == "rm":
            continue
        if re.search(pattern, command, re.IGNORECASE | re.MULTILINE):
            return True, reason
    return False, ""


def log(entry: dict):
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        with LOG_FILE.open("a", encoding="utf8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except OSError:
        pass


def main() -> int:
    raw = sys.stdin.read()
    try:
        payload = json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError:
        return 0
    command = (payload.get("tool_input") or {}).get("command")
    if not isinstance(command, str) or not command.strip():
        return 0
    blocked, reason = check(command)
    if not blocked:
        return 0
    log({
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "command": command,
        "project_path": payload.get("cwd") or os.getcwd(),
        "reason": reason,
        "session_id": payload.get("session_id", ""),
    })
    sys.stderr.write(
        f"BLOCKED by pre-tool-use guard: {reason}\n"
        f"Command: {command.replace(chr(10), ' ')[:500]}\n"
        "This command matched a destructive pattern and was NOT executed.\n"
        "Ask the user to run it manually if it was intentional.\n"
    )
    return 2


if __name__ == "__main__":
    sys.exit(main())
