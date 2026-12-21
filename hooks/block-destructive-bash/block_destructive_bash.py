#!/usr/bin/env python3
"""Claude Code PreToolUse hook: block destructive Bash commands.

Protocol (Claude Code hooks):
  - Receives a JSON object on stdin, e.g.
    {"hook_event_name": "PreToolUse", "tool_name": "Bash",
     "cwd": "/path/to/project", "tool_input": {"command": "rm -rf /"}}
  - Exit 0  -> command allowed to run.
  - Exit 2  -> command blocked; text on stderr is shown to Claude as the
               reason. Every block is appended to ~/.claude/hooks/blocked.log.

Rules (see README.md for the full list and the deliberate escape hatch):
  rm -rf (recursive+force, incl. long flags), DROP TABLE, TRUNCATE,
  DELETE FROM without WHERE, git push --force / -f, mkfs, `dd of=/dev/...`,
  fork bomb, writes to raw block devices, `curl|bash` / `wget|sh`.

Override: append the marker `claude-hook:allow` anywhere in the command to
let it through (e.g. a deliberate `rm -rf build # claude-hook:allow`).
Overrides are NOT written to blocked.log.

Fail-open policy: if stdin is not valid JSON or has no Bash command, exit 0.
A malformed hook payload must never brick the user's shell session.
"""

import json
import os
import re
import sys
from datetime import datetime, timezone

ALLOW_MARKER = "claude-hook:allow"
LOG_ENV = "CLAUDE_HOOK_LOG"


def blocked_log_path() -> str:
    override = os.environ.get(LOG_ENV)
    if override:
        return override
    return os.path.expanduser(os.path.join("~", ".claude", "hooks", "blocked.log"))


def log_block(command: str, cwd: str, rule: str) -> None:
    path = blocked_log_path()
    try:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
        # One line per block; keep the log greppable and single-line safe.
        safe_cmd = command.replace("\n", "\\n").replace("\r", "\\r")
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(f"[{ts}] rule={rule} cwd={cwd} command={safe_cmd}\n")
    except OSError:
        # Logging must never crash the hook itself.
        pass


# --------------------------------------------------------------------------
# Rule checkers. Each returns a human-readable reason, or None to allow.
# `cmd` is the original command; `low` is a whitespace-normalised lowercase
# copy used for case-insensitive SQL / git matching.
# --------------------------------------------------------------------------

def _rm_recursive_force(cmd: str) -> bool:
    """True if an `rm` invocation combines recursive + force.

    Handles short clusters (-rf, -fr, -Rf, -r -f) and long flags
    (--recursive --force). Scans token-by-token so `ls && rm -rf /` is
    caught, while `echo rm -rf` after a non-rm head token is not mistaken
    for a real rm unless rm starts a command segment.
    """
    segments = re.split(r"&&|\|\||;|\|", cmd)
    for seg in segments:
        tokens = seg.strip().split()
        if not tokens:
            continue
        # Strip leading env assignments like FOO=bar rm -rf /
        i = 0
        while i < len(tokens) and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", tokens[i]):
            i += 1
        if i >= len(tokens) or os.path.basename(tokens[i]) != "rm":
            continue
        flags = [t for t in tokens[i + 1:] if t.startswith("-") and t != "--"]
        has_r = any(
            f.startswith("--recursive") or (not f.startswith("--") and ("r" in f or "R" in f))
            for f in flags
        )
        has_f = any(
            f.startswith("--force") or (not f.startswith("--") and "f" in f)
            for f in flags
        )
        if has_r and has_f:
            return True
    return False


def check(command: str):
    """Return (rule_name, reason) if blocked, else None."""
    if ALLOW_MARKER in command:
        return None

    low = re.sub(r"\s+", " ", command.lower())

    if _rm_recursive_force(command):
        return (
            "rm-rf",
            "Blocked `rm` with recursive+force flags (rm -rf). This can "
            "irreversibly delete whole directory trees. If you really mean "
            "it, re-run with an exact target list, or append "
            f"`{ALLOW_MARKER}` to the command to override deliberately.",
        )

    if re.search(r"\bdrop\s+table\b", low):
        return (
            "drop-table",
            "Blocked `DROP TABLE`: this permanently destroys a table and all "
            "its data. Use a migration with a rollback path instead, or add "
            f"`{ALLOW_MARKER}` if this is a deliberate, backed-up operation.",
        )

    if re.search(r"\btruncate\s+(table\s+)?[\"'`\w]", low):
        return (
            "truncate",
            "Blocked `TRUNCATE`: this empties a table instantly and usually "
            "cannot be rolled back. Prefer `DELETE` with an explicit WHERE "
            "in a transaction, or add "
            f"`{ALLOW_MARKER}` for a deliberate, backed-up reset.",
        )

    m = re.search(r"\bdelete\s+from\b", low)
    if m and not re.search(r"\bwhere\b", low[m.start():]):
        return (
            "delete-without-where",
            "Blocked `DELETE FROM` without a WHERE clause: this deletes "
            "every row in the table. Add an explicit WHERE condition "
            "(run it inside a transaction and check the affected row count "
            "first), or add "
            f"`{ALLOW_MARKER}` if deleting all rows is truly intended.",
        )

    # git push --force / -f. --force-with-lease is deliberately ALLOWED:
    # it is the safe replacement and the block message recommends it.
    if re.search(r"\bgit\b[^|;&]*\bpush\b", low):
        if re.search(r"--force-with-lease\b", low):
            pass
        elif re.search(r"--force(-if-includes)?(\s|$)", low) or re.search(
            r"\bpush\b[^|;&]*(?:\s|^)-[a-z]*f[a-z]*(\s|$)", low
        ):
            return (
                "git-push-force",
                "Blocked `git push --force`: force-pushing rewrites shared "
                "history and can destroy collaborators' work. Use "
                "`git push --force-with-lease` instead, or add "
                f"`{ALLOW_MARKER}` if rewriting this branch is deliberate.",
            )

    if re.search(r"\bmkfs(\.\w+)?\b", low):
        return (
            "mkfs",
            "Blocked `mkfs`: formatting a filesystem destroys all data on "
            "the device. Double-check the device path first.",
        )

    if re.search(r"\bdd\b[^|;&]*\bof=/dev/", low):
        return (
            "dd-of-dev",
            "Blocked `dd` writing directly to a `/dev/` device: a wrong "
            "device argument permanently overwrites a disk.",
        )

    if re.search(r":\s*\(\s*\)\s*\{\s*:\s*\|\s*:\s*&\s*\}", command):
        return (
            "fork-bomb",
            "Blocked fork bomb pattern: this is a denial-of-service against "
            "the machine itself and is never a legitimate build/test step.",
        )

    if re.search(r">\s*/dev/(sd|hd|nvme|mmcblk)\w*", low):
        return (
            "write-raw-device",
            "Blocked redirection onto a raw block device "
            "(/dev/sd*, /dev/nvme*, ...): this overwrites the disk directly.",
        )

    if re.search(r"\b(curl|wget)\b[^|;&]*\|\s*(sudo\s+)?(bash|sh|zsh)\b", low):
        return (
            "pipe-to-shell",
            "Blocked piping a network download straight into a shell "
            "(`curl ... | bash`): remote code would execute unreviewed. "
            "Download the script, inspect it, then run it explicitly.",
        )

    return None


def main() -> int:
    raw = sys.stdin.read()
    try:
        payload = json.loads(raw) if raw.strip() else {}
    except (json.JSONDecodeError, ValueError):
        return 0  # fail open on malformed input, per module docstring

    if payload.get("tool_name") != "Bash":
        return 0

    tool_input = payload.get("tool_input") or {}
    command = tool_input.get("command") or ""
    if not command.strip():
        return 0

    hit = check(command)
    if hit is None:
        return 0

    rule, reason = hit
    cwd = payload.get("cwd") or os.getcwd()
    log_block(command, cwd, rule)
    print(f"[block-destructive-bash] {reason}", file=sys.stderr)
    print(f"Blocked command: {command}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
