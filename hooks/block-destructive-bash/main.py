#!/usr/bin/env python3
"""
Claude Code PreToolUse hook: block destructive Bash commands.

Reads hook payload JSON from stdin, inspects tool_input.command,
and emits a JSON decision on stdout. Blocked attempts are appended
to ~/.claude/hooks/blocked.log.

Fail-open on internal errors so normal workflows are never broken.
"""

from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

LOG_DIR = Path(os.environ.get("CLAUDE_HOOKS_DIR", Path.home() / ".claude" / "hooks"))
LOG_FILE = LOG_DIR / "blocked.log"


# ---------------------------------------------------------------------------
# Pattern detection (case-insensitive)
# ---------------------------------------------------------------------------

_RM_CMD_RE = re.compile(r"(?:^|[;&|`$(\s])rm(?=\s|$)", re.IGNORECASE)


def _has_rm_rf(cmd: str) -> bool:
    if not _RM_CMD_RE.search(cmd):
        return False
    # Split into tokens to handle `rm -rf`, `rm -fr`, `rm -r -f`, `rm --recursive --force`
    tokens = re.split(r"\s+", cmd.strip())
    has_r = False
    has_f = False
    for tok in tokens:
        low = tok.lower()
        if low in ("-r", "--recursive"):
            has_r = True
        elif low in ("-f", "--force"):
            has_f = True
        elif tok.startswith("-") and not tok.startswith("--"):
            letters = low[1:]
            if "r" in letters:
                has_r = True
            if "f" in letters:
                has_f = True
    return has_r and has_f


_DROP_TABLE_RE = re.compile(r"\bDROP\s+TABLE\b", re.IGNORECASE)
_TRUNCATE_RE = re.compile(r"\bTRUNCATE\b", re.IGNORECASE)
_DELETE_FROM_RE = re.compile(r"\bDELETE\s+FROM\b", re.IGNORECASE)
_WHERE_RE = re.compile(r"\bWHERE\b", re.IGNORECASE)

_GIT_PUSH_RE = re.compile(r"\bgit\s+push\b", re.IGNORECASE)
_GIT_FORCE_RE = re.compile(r"(?:^|\s)(?:-f|--force)(?=\s|$)", re.IGNORECASE)
_GIT_FORCE_LEASE_RE = re.compile(r"--force-with-lease", re.IGNORECASE)


def _strip_sql_comments(sql: str) -> str:
    # Remove -- line comments and /* */ block comments
    sql = re.sub(r"/\*.*?\*/", " ", sql, flags=re.DOTALL)
    sql = re.sub(r"--[^\n]*", " ", sql)
    return sql


def _has_delete_without_where(cmd: str) -> bool:
    if not _DELETE_FROM_RE.search(cmd):
        return False
    cleaned = _strip_sql_comments(cmd)
    # Split on semicolons; check each statement containing DELETE FROM
    for stmt in cleaned.split(";"):
        if _DELETE_FROM_RE.search(stmt) and not _WHERE_RE.search(stmt):
            return True
    return False


def _has_git_force_push(cmd: str) -> bool:
    if not _GIT_PUSH_RE.search(cmd):
        return False
    # --force-with-lease is considered safer; allow it
    if _GIT_FORCE_LEASE_RE.search(cmd):
        return False
    return bool(_GIT_FORCE_RE.search(cmd))


def detect_danger(cmd: str) -> Optional[str]:
    """Return a human-readable reason if the command is destructive, else None."""
    if not cmd or not isinstance(cmd, str):
        return None

    if _has_rm_rf(cmd):
        return (
            "Command uses `rm` with recursive+force flags (e.g. `rm -rf`). "
            "This can irreversibly delete files. Use a narrower path, "
            "or run without `-f`/`--force` so the user can confirm."
        )

    if _DROP_TABLE_RE.search(cmd):
        return (
            "Command contains `DROP TABLE`, which permanently removes a table "
            "and its data. Ask the user to confirm or use a migration tool."
        )

    if _TRUNCATE_RE.search(cmd):
        return (
            "Command contains `TRUNCATE`, which deletes all rows in a table "
            "without a WHERE clause. Ask the user to confirm."
        )

    if _has_delete_without_where(cmd):
        return (
            "Command contains `DELETE FROM` without a `WHERE` clause, which "
            "would delete every row in the table. Add a WHERE clause or ask "
            "the user to confirm."
        )

    if _has_git_force_push(cmd):
        return (
            "Command runs `git push` with `--force`/`-f`, which can overwrite "
            "remote history. Prefer `--force-with-lease`, or ask the user to "
            "confirm."
        )

    return None


# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

def _log_block(command: str, cwd: str, reason: str) -> None:
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        ts = datetime.now().astimezone().isoformat(timespec="seconds")
        entry = {
            "timestamp": ts,
            "command": command,
            "project_path": cwd,
            "reason": reason,
        }
        with LOG_FILE.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except Exception:
        # Never let logging failures break the hook
        pass


# ---------------------------------------------------------------------------
# Hook I/O
# ---------------------------------------------------------------------------

def _read_payload() -> Dict[str, Any]:
    try:
        raw = sys.stdin.read()
        if not raw.strip():
            return {}
        return json.loads(raw)
    except Exception:
        return {}


def main() -> int:
    try:
        payload = _read_payload()
        tool_name = payload.get("tool_name") or payload.get("toolName") or ""
        tool_input = payload.get("tool_input") or payload.get("toolInput") or {}
        command = ""
        if isinstance(tool_input, dict):
            command = tool_input.get("command") or ""
        cwd = payload.get("cwd") or os.getcwd()

        # Only inspect Bash tool calls
        if tool_name and tool_name.lower() != "bash":
            return 0

        reason = detect_danger(command)
        if reason:
            _log_block(command, cwd, reason)
            sys.stderr.write(
                f"Blocked by pre-tool-use hook: {reason}\n"
                f"Attempted command: {command}\n"
            )
            sys.stderr.flush()
            return 2

        return 0
    except Exception:  # fail-open
        return 0


if __name__ == "__main__":
    sys.exit(main())
