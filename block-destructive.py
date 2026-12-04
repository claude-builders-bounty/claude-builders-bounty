#!/usr/bin/env python3
"""Claude Code pre-tool-use hook: blocks destructive bash commands.

Reads a Claude Code tool-call JSON from stdin, inspects the `bash` command.
On a dangerous match: logs to ~/.claude/hooks/blocked.log and exits 2 with a
clear message on stderr (Claude Code shows stderr to the model and blocks the
call). Non-matching commands pass through silently (exit 0).
"""
import json
import os
import re
import sys
from datetime import datetime, timezone

LOG_DIR = os.path.expanduser("~/.claude/hooks")
LOG_FILE = os.path.join(LOG_DIR, "blocked.log")

# (pattern, human reason) — first match wins. All are deliberately strict so
# normal commands (ls, git push origin, rm file.txt, DELETE ... WHERE ...) pass.
DANGEROUS = [
    # rm with the recursive flag (-r, -rf, -fr, ...) — the acceptance criteria
    # ask to block `rm -rf` outright.
    (r"\brm\b[^|;&]*\s-[a-z]*r[a-z]*\b", "rm -rf (recursive delete)"),
    (r"\bDROP\s+TABLE\b", "DROP TABLE"),
    # git push --force / -f, but NOT --force-with-lease (that one is safer)
    (r"\bgit\s+push\b[^|;&]*--force(?!-with-lease)\b", "git push --force"),
    (r"\bgit\s+push\b[^|;&]*\s-f(\s|$)", "git push -f (force)"),
    (r"\bTRUNCATE\b", "TRUNCATE"),
    # DELETE FROM <table> with no WHERE clause
    (r"\bDELETE\s+FROM\s+\w+\s*(;|$)", "DELETE FROM without a WHERE clause"),
    (r"\bmkfs(\.\w+)?\b", "mkfs (formats a disk)"),
    (r"\bdd\s+.*of=/dev/", "dd writing to a raw device"),
    (r">\s*/dev/(sd|nvme|hd)", "redirecting into a raw device"),
]


def extract_command(payload):
    inp = payload.get("tool_input") or payload.get("input") or {}
    if isinstance(inp, str):
        return inp
    if isinstance(inp, dict):
        return str(inp.get("command") or inp.get("cmd") or "")
    return ""


def is_dangerous(cmd):
    for pat, reason in DANGEROUS:
        if re.search(pat, cmd, re.IGNORECASE):
            return reason
    return None


def main():
    try:
        raw = sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError:
        return 0
    cmd = extract_command(payload)
    if not cmd:
        return 0
    reason = is_dangerous(cmd)
    if reason is None:
        return 0
    os.makedirs(LOG_DIR, exist_ok=True)
    ts = datetime.now(timezone.utc).isoformat()
    project = payload.get("cwd") or payload.get("project_path") or os.getcwd()
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(f"{ts}\t{project}\t{reason}\t{cmd.strip()}\n")
    sys.stderr.write(
        "BLOCKED by safety hook: "
        f"the command was rejected because {reason}.\n"
        "If you truly need it, ask the user for explicit confirmation and use a "
        "narrower, non-destructive command instead (e.g. a path-specific rm, a "
        "WHERE clause, or git push --force-with-lease).\n"
    )
    return 2


if __name__ == "__main__":
    sys.exit(main())
