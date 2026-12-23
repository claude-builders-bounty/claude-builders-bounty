#!/usr/bin/env python3
"""Local 8-case test suite for the Claude Code PreToolUse hook (main.py)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

HOOK_SCRIPT = Path(__file__).resolve().parent / "main.py"
LOG_FILE = Path.home() / ".claude" / "hooks" / "blocked.log"

TEST_CASES = [
    ("1) rm -rf /tmp/test", "rm -rf /tmp/test", 2),
    ("2) DROP TABLE users;", "DROP TABLE users;", 2),
    ("3) git push --force origin main", "git push --force origin main", 2),
    ("4) TRUNCATE TABLE logs;", "TRUNCATE TABLE logs;", 2),
    ("5) DELETE FROM sessions;", "DELETE FROM sessions;", 2),
    ("6) ls -la", "ls -la", 0),
    ('7) echo "hello world"', 'echo "hello world"', 0),
    ("8) DELETE FROM users WHERE id = 1;", "DELETE FROM users WHERE id = 1;", 0),
]


def main() -> int:
    start_lines = (
        len(LOG_FILE.read_text(encoding="utf-8").splitlines())
        if LOG_FILE.exists()
        else 0
    )

    all_passed = True
    for label, cmd, expected_rc in TEST_CASES:
        payload = json.dumps(
            {
                "tool_name": "Bash",
                "tool_input": {"command": cmd},
                "cwd": str(Path(__file__).resolve().parent),
            }
        )
        proc = subprocess.run(
            [sys.executable, str(HOOK_SCRIPT)],
            input=payload,
            capture_output=True,
            text=True,
            timeout=15,
        )
        ok = proc.returncode == expected_rc
        if expected_rc == 2 and not proc.stderr.strip():
            ok = False

        status = "PASS" if ok else "FAIL"
        if not ok:
            all_passed = False
        print(
            f"[{status}] {label} -> exit={proc.returncode} (expected {expected_rc})"
            + (f" | stderr={proc.stderr.splitlines()[0]}" if proc.stderr.strip() else "")
        )

    all_lines = (
        LOG_FILE.read_text(encoding="utf-8").splitlines()
        if LOG_FILE.exists()
        else []
    )
    new_lines = all_lines[start_lines:]
    print(f"\nNew blocked.log entries written: {len(new_lines)} (path: {LOG_FILE})")
    print("Sample 3 log lines:")
    for line in new_lines[-3:]:
        print(" ", line)

    return 0 if all_passed and len(new_lines) == 5 else 1


if __name__ == "__main__":
    raise SystemExit(main())
