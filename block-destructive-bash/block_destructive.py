#!/usr/bin/env python3
"""Claude Code pre-tool-use hook: blocks destructive bash commands."""

import json
import os
import re
import sys
import datetime

BLOCKED_LOG = os.path.expanduser("~/.claude/hooks/blocked.log")
SETTINGS = os.path.expanduser("~/.claude/settings.json")

PATTERNS = [
    ("rm -rf", re.compile(r"\brm\s+-rf\b", re.IGNORECASE)),
    ("DROP TABLE", re.compile(r"\bDROP\s+TABLE\b", re.IGNORECASE)),
    ("git push --force", re.compile(r"\bgit\s+push\s+--force\b", re.IGNORECASE)),
    ("TRUNCATE", re.compile(r"\bTRUNCATE\b", re.IGNORECASE)),
]


def is_blocked(command):
    for label, pat in PATTERNS:
        if pat.search(command):
            return label
    if re.search(r"\bDELETE\s+FROM\b", command, re.IGNORECASE):
        if not re.search(r"\bWHERE\b", command, re.IGNORECASE):
            return "DELETE FROM without WHERE"
    return None


def log_blocked(command, project):
    os.makedirs(os.path.dirname(BLOCKED_LOG), exist_ok=True)
    ts = datetime.datetime.now().isoformat()
    with open(BLOCKED_LOG, "a", encoding="utf-8") as f:
        f.write(f"{ts} | {command} | {project}\n")


def install():
    import json as _json
    os.makedirs(os.path.dirname(SETTINGS), exist_ok=True)
    try:
        with open(SETTINGS, encoding="utf-8") as f:
            settings = _json.load(f)
    except (FileNotFoundError, _json.JSONDecodeError):
        settings = {}
    hooks = settings.setdefault("hooks", {})
    pre = hooks.setdefault("PreToolUse", [])
    cmd = "python3 ~/.claude/hooks/block_destructive.py"
    entry = {"matcher": "Bash", "hooks": [{"type": "command", "command": cmd}]}
    if not any(e.get("matcher") == "Bash" and any(h.get("command") == cmd for h in e.get("hooks", [])) for e in pre):
        pre.append(entry)
    with open(SETTINGS, "w", encoding="utf-8") as f:
        _json.dump(settings, f, indent=2)
    print("Installed block_destructive hook into", SETTINGS)


def main():
    if "--install" in sys.argv:
        install()
        return

    try:
        data = json.load(sys.stdin)
    except Exception:
        sys.exit(0)

    if data.get("tool_name") != "Bash":
        sys.exit(0)

    command = (data.get("tool_input") or {}).get("command", "")
    project = data.get("cwd") or os.getcwd()

    label = is_blocked(command)
    if label:
        log_blocked(command, project)
        sys.stderr.write(
            f"Blocked: '{label}' detected in command. "
            "This destructive operation is not allowed.\n"
        )
        sys.exit(2)

    sys.exit(0)


if __name__ == "__main__":
    main()
