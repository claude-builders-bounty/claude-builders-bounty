#!/usr/bin/env python3
"""
Claude Code PreToolUse hook — blocks destructive shell commands.

Contract: read the hook JSON from stdin, decide, print a decision, exit 0.
Never raise. A guard that crashes mid-session is worse than no guard.

Blocked patterns (the bounty list):
  rm -rf            tree delete, no prompt, no undo
  DROP TABLE/DATABASE/SCHEMA
  TRUNCATE TABLE
  DELETE FROM ...   without a WHERE clause
  git push --force  (including -f; --force-with-lease is allowed on purpose)

Every block is appended to ~/.claude/hooks/blocked.log as one JSON line with
timestamp, the attempted command and the project path.
"""

from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime, timezone

LOG_PATH = os.path.expanduser("~/.claude/hooks/blocked.log")

SQL_DROP = re.compile(r"\b(?:drop\s+(?:table|database|schema|view)|truncate\s+table)\b", re.IGNORECASE)
SQL_DELETE = re.compile(r"\bdelete\s+from\b", re.IGNORECASE)
SQL_WHERE = re.compile(r"\bwhere\b", re.IGNORECASE)


def _tokens(command: str) -> list[str]:
    """Coarse split. Good enough for `rm` flags; not a shell parser."""
    return re.split(r"\s+|(?=[;&|])", command.strip())


def _is_rm_rf(command: str) -> bool:
    toks = [t for t in _tokens(command) if t]
    for i, tok in enumerate(toks):
        if os.path.basename(tok) != "rm":
            continue
        flags = ""
        for nxt in toks[i + 1:]:
            if nxt.startswith("-") and not nxt.startswith("--"):
                flags += nxt[1:]
            elif nxt.startswith("--"):
                if nxt in ("--recursive",):
                    flags += "r"
                elif nxt in ("--force",):
                    flags += "f"
            else:
                break
        if "r" in flags.lower() and "f" in flags.lower():
            return True
    return False


def _is_force_push(command: str) -> bool:
    if not re.search(r"\bgit\s+push\b", command):
        return False
    # --force-with-lease is the safe variant: it refuses to clobber unseen work.
    if "--force-with-lease" in command:
        return False
    return bool(re.search(r"(?:^|\s)(?:--force|-f)(?:\s|$)", command))


def _delete_without_where(command: str) -> bool:
    for stmt in re.split(r";|\n", command):
        if SQL_DELETE.search(stmt) and not SQL_WHERE.search(stmt):
            return True
    return False


def classify(command: str) -> tuple[str, str] | None:
    """Return (rule, why) for a destructive command, else None."""
    if _is_rm_rf(command):
        return "rm-rf", "rm -rf deletes a directory tree with no prompt and no undo."
    if SQL_DROP.search(command):
        return "drop-or-truncate", "DROP/TRUNCATE removes schema or rows irreversibly."
    if _delete_without_where(command):
        return "delete-without-where", "DELETE FROM without WHERE empties the table; add a WHERE clause if you meant a subset."
    if _is_force_push(command):
        return "git-push-force", "force-push rewrites remote history and can drop a collaborator's commits. Use --force-with-lease after a fetch."
    return None


def _log(command: str, rule: str, project: str) -> None:
    try:
        os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
        entry = {
            "ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "rule": rule,
            "command": command,
            "project": project,
        }
        with open(LOG_PATH, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except OSError:
        pass  # logging failure must not change the decision


def main() -> int:
    raw = sys.stdin.read()
    try:
        payload = json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError:
        return 0

    tool_input = payload.get("tool_input") or {}
    command = tool_input.get("command") or ""
    if not isinstance(command, str) or not command.strip():
        return 0

    hit = classify(command)
    if hit is None:
        return 0  # allow, silently

    rule, why = hit
    _log(command, rule, payload.get("cwd") or os.getcwd())

    print(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "deny",
                    "permissionDecisionReason": (
                        f"Blocked by destructive-command guard ({rule}).\n"
                        f"Command: {command}\n"
                        f"Why: {why}\n"
                        "If it was intended, run it yourself outside the agent or narrow it."
                    ),
                }
            }
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
