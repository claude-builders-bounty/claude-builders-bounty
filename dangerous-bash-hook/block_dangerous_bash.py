#!/usr/bin/env python3
"""Claude Code PreToolUse hook: block dangerous bash commands.

Reads the PreToolUse JSON payload from stdin. When the tool is Bash and the
command matches a destructive pattern, the attempt is appended to
~/.claude/hooks/blocked.log and the hook exits 2 with an explanation on
stderr, which Claude Code shows to the model as the block reason.
Anything else exits 0 silently.

Stdlib only. Python 3.8+.
"""
import json
import os
import re
import sys
from datetime import datetime, timezone

LOG_PATH = os.path.expanduser("~/.claude/hooks/blocked.log")

# (regex, label) - matched case-insensitively against the command string.
PATTERNS = [
    # rm with both recursive and force flags, any order or combined: -rf, -fr, -r -f, --recursive --force
    (re.compile(r"\brm\b[^|;&]*(-[a-z]*r[a-z]*f[a-z]*\b|-[a-z]*f[a-z]*r[a-z]*\b|--recursive[^|;&]*--force|--force[^|;&]*--recursive)", re.I),
     "recursive forced delete (rm -rf)"),
    (re.compile(r"\bDROP\s+(TABLE|DATABASE|SCHEMA)\b", re.I), "DROP TABLE/DATABASE"),
    (re.compile(r"\brm\b[^|;&]*(--[a-z-]*recursive|-[a-z]*r[a-z]*\b)[^|;&]*(--[a-z-]*force|-[a-z]*f[a-z]*\b)", re.I),
     "recursive forced delete (rm -rf)"),
    # --force as an exact token, or a short-flag cluster containing f.
    # --force-with-lease is deliberately allowed: it refuses to overwrite
    # unseen remote history, so it is not the destructive form.
    (re.compile(r"\bgit\b[^|;&]*\bpush\b[^|;&]*(--force(?![\w-])|(?<![\w-])-[a-z]*f[a-z]*\b)", re.I), "git force push"),
    (re.compile(r"\bTRUNCATE\b\s*(TABLE\s*)?[A-Za-z_\"`][\w\"`$.]*", re.I), "TRUNCATE"),
    # DELETE FROM <table> with no WHERE clause before end-of-statement
    (re.compile(r"\bDELETE\s+FROM\s+[\w\"`$.]+\s*(;|$)", re.I), "DELETE FROM without WHERE"),
]

# Destructive SQL can hide inside strings handed to a client, e.g.
# psql -c "DROP TABLE users" - the word patterns above still match, which is
# intentional: the command text itself is what we gate.


def find_block(command):
    for rx, label in PATTERNS:
        if rx.search(command):
            return label
    return None


def log_block(command, project_path, label):
    try:
        os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
        ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
        one_line = " ".join(command.split())
        with open(LOG_PATH, "a", encoding="utf-8") as fh:
            fh.write(f"{ts} | {label} | {project_path} | {one_line}\n")
    except OSError:
        pass  # logging must never crash the hook or let the command through


def main():
    raw = sys.stdin.read()
    try:
        payload = json.loads(raw) if raw.strip() else {}
    except (ValueError, TypeError):
        return 0  # unparseable payload: do not interfere

    if payload.get("tool_name") != "Bash":
        return 0

    tool_input = payload.get("tool_input") or {}
    command = tool_input.get("command") or ""
    if not command:
        return 0

    label = find_block(command)
    if not label:
        return 0

    project_path = payload.get("cwd") or os.getcwd()
    log_block(command, project_path, label)

    sys.stderr.write(
        f"Blocked by dangerous-bash hook: {label} detected in command.\n"
        f"Command: {' '.join(command.split())}\n"
        "This operation is destructive and irreversible. "
        "If you truly intend it, stop and ask the user to run it manually "
        "or confirm explicitly; do not retry with obfuscation.\n"
    )
    return 2


if __name__ == "__main__":
    sys.exit(main())
