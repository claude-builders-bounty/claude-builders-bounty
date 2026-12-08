#!/usr/bin/env python3
"""Claude Code PreToolUse hook: blocks destructive Bash commands.

Contract (Claude Code hooks):
  - Reads hook event JSON from stdin.
  - Exit 0  -> allow the tool call.
  - Exit 2  -> BLOCK the tool call; stderr is shown to Claude.

Blocks:
  * rm -rf (and -fr / -r -f / --recursive --force variants)
  * git push --force / -f
  * DROP TABLE
  * TRUNCATE
  * DELETE FROM ... (without a WHERE clause)

Every blocked attempt is appended to ~/.claude/hooks/blocked.log as:
  <timestamp>\t<project path>\t<rule>\t<command>

Manual test:
  python3 pre_tool_use.py --command "rm -rf /tmp/x"; echo "exit=$?"
"""
from __future__ import annotations

import datetime
import json
import os
import re
import sys

LOG_PATH = os.environ.get(
    "CLAUDE_HOOK_LOG", os.path.expanduser("~/.claude/hooks/blocked.log")
)


def _tokens(command: str) -> list[str]:
    return re.split(r"\s+", command.strip())


def _strip_quoted(command: str) -> str:
    """Remove '...' and \"...\" segments so echo/grep of a pattern isn't blocked."""
    return re.sub(r"'[^']*'|\"[^\"]*\"", "''", command)


# If any of these appear in a command, re-check the raw text too, because the
# destructive payload may live inside quotes (bash -c "rm -rf", psql -c "...").
RAW_CHECK_TOKENS = {
    "bash", "sh", "zsh", "dash", "eval",
    "psql", "mysql", "mariadb", "sqlite3", "mongosh", "mongo", "clickhouse-client",
}


def _is_rm_rf(command: str) -> bool:
    """True only when `rm` is called with BOTH recursive and force flags."""
    tokens = _tokens(command)
    for i, token in enumerate(tokens):
        if token.strip("'\"").rsplit("/", 1)[-1] != "rm":
            continue
        j = i + 1
        recursive = force = False
        while j < len(tokens) and tokens[j].startswith("-"):
            flag = tokens[j]
            if flag == "--recursive":
                recursive = True
            elif flag == "--force":
                force = True
            elif not flag.startswith("--"):
                letters = flag[1:]
                if "r" in letters or "R" in letters:
                    recursive = True
                if "f" in letters:
                    force = True
            j += 1
        if recursive and force:
            return True
    return False


def _find_violation(command: str) -> tuple[str | None, str | None]:
    """Return (rule_name, human_reason) for the first matching rule."""
    if _is_rm_rf(command):
        return (
            "rm -rf",
            "Recursive forced delete (rm -rf) can permanently destroy files and directories.",
        )
    if re.search(r"\bgit\s+push\b", command) and re.search(
        r"(^|\s)(--force|-f)(\s|$)", command
    ):
        return (
            "git push --force",
            "Force push overwrites remote history and can erase other people's commits.",
        )
    if re.search(r"\bDROP\s+TABLE\b", command, re.IGNORECASE):
        return (
            "DROP TABLE",
            "DROP TABLE permanently deletes a database table and every row in it.",
        )
    if re.search(r"\bTRUNCATE\b", command, re.IGNORECASE):
        return (
            "TRUNCATE",
            "TRUNCATE empties a database table and may not be roll-backable.",
        )
    if re.search(r"\bDELETE\s+FROM\b", command, re.IGNORECASE) and not re.search(
        r"\bWHERE\b", command, re.IGNORECASE
    ):
        return (
            "DELETE FROM without WHERE",
            "DELETE FROM without a WHERE clause deletes every row in the table.",
        )
    return None, None


def _read_command() -> tuple[str, str]:
    """Return (command, cwd) from either argv (manual test) or stdin (hook)."""
    if "--command" in sys.argv:
        idx = sys.argv.index("--command")
        command = sys.argv[idx + 1] if idx + 1 < len(sys.argv) else ""
        return command, os.getcwd()

    raw = sys.stdin.read()
    if not raw.strip():
        return "", os.getcwd()
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return "", os.getcwd()

    tool_name = data.get("tool_name")
    if tool_name and tool_name != "Bash":
        return "", os.getcwd()

    tool_input = data.get("tool_input") or {}
    command = tool_input.get("command") or ""
    cwd = data.get("cwd") or os.getcwd()
    return command, cwd


def _log_block(cwd: str, rule: str, command: str) -> None:
    timestamp = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    line = f"{timestamp}\t{cwd}\t{rule}\t{command}\n"
    try:
        os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
        with open(LOG_PATH, "a", encoding="utf-8") as handle:
            handle.write(line)
    except OSError:
        # Never let logging failures break the hook itself.
        pass


def main() -> int:
    command, cwd = _read_command()
    if not command.strip():
        return 0

    # Scan with quoted strings removed (so `echo 'DROP TABLE'` passes), then
    # re-scan the raw text if a shell/DB client could hide the payload in quotes.
    rule, reason = _find_violation(_strip_quoted(command))
    if rule is None and any(
        tok.strip("'\"").rsplit("/", 1)[-1] in RAW_CHECK_TOKENS for tok in _tokens(command)
    ):
        rule, reason = _find_violation(command)

    if rule is None:
        return 0

    _log_block(cwd, rule, command)
    sys.stderr.write(
        f"[pre-tool-use] BLOCKED ({rule}): {reason}\nCommand: {command}\n"
        "If this is intentional, re-run it manually or adjust the hook rule.\n"
    )
    return 2


if __name__ == "__main__":
    sys.exit(main())
