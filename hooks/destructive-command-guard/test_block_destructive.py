#!/usr/bin/env python3
"""Standalone checks for the guard. Run: python3 test_block_destructive.py"""
import json
import subprocess
import sys
import os

HERE = os.path.dirname(os.path.abspath(__file__))
HOOK = os.path.join(HERE, "block_destructive.py")

BLOCKED = [
    "rm -rf /tmp/build",
    "rm -r -f ./dist",
    "rm -fr node_modules",
    "sudo rm -rf /",
    "DROP TABLE users;",
    "drop database prod",
    "TRUNCATE TABLE events",
    "DELETE FROM users",
    "psql -c 'DELETE FROM orders'",
    "git push --force",
    "git push origin main -f",
]

ALLOWED = [
    "rm notes.txt",
    "rm -r ./cache",
    "ls -la",
    "git status",
    "git push origin feature/x",
    "git push --force-with-lease origin main",
    "DELETE FROM users WHERE id = 1",
    "SELECT * FROM users",
    "echo hello",
    "npm test",
]


def run(command: str) -> str:
    payload = json.dumps({"tool_input": {"command": command}, "cwd": "/tmp/project"})
    out = subprocess.run(
        [sys.executable, HOOK], input=payload, capture_output=True, text=True, timeout=25
    )
    assert out.returncode == 0, f"hook exited {out.returncode} on: {command}"
    return out.stdout.strip()


def main() -> int:
    failures = []
    for cmd in BLOCKED:
        out = run(cmd)
        if not out:
            failures.append(f"should block but allowed: {cmd}")
            continue
        decision = json.loads(out)["hookSpecificOutput"]
        if decision["permissionDecision"] != "deny":
            failures.append(f"wrong decision for: {cmd} -> {decision}")

    for cmd in ALLOWED:
        out = run(cmd)
        if out:
            failures.append(f"should allow but blocked: {cmd} -> {out[:80]}")

    if failures:
        print("FAIL")
        for f in failures:
            print(" -", f)
        return 1
    print(f"OK — {len(BLOCKED)} blocked, {len(ALLOWED)} allowed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
