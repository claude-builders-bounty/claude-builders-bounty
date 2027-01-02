import os
import subprocess
import sys
import json

HERE = os.path.dirname(os.path.abspath(__file__))
HOOK = os.path.join(HERE, "block_destructive.py")

BLOCK = [
    "rm -rf build",
    "rm -fr /tmp/x",
    "rm -r -f dir",
    "DROP TABLE users;",
    "psql -c 'drop table orders'",
    "TRUNCATE logs",
    "TRUNCATE TABLE logs",
    "git push --force origin main",
    "git push -f",
    "git push origin main --force-with-lease",
    "sqlite3 db.sqlite 'DELETE FROM users;'",
    "DELETE FROM users",
]
ALLOW = [
    "ls -la",
    "rm file.txt",
    "rm -i notes.md",
    "git push origin main",
    "git status",
    "sqlite3 db.sqlite 'DELETE FROM users WHERE id=1;'",
    "SELECT * FROM users",
    "echo 'truncated text'",
]


def run(cmd: str) -> int:
    payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": cmd}, "cwd": HERE})
    p = subprocess.run([sys.executable, HOOK], input=payload.encode("utf-8"), capture_output=True)
    return p.returncode


def main() -> int:
    fails = []
    for c in BLOCK:
        if run(c) != 2:
            fails.append(("должна блокироваться", c))
    for c in ALLOW:
        if run(c) != 0:
            fails.append(("должна проходить", c))
    if fails:
        for kind, c in fails:
            print("FAIL", kind, "->", c)
        return 1
    print(f"OK: {len(BLOCK)} блокируются, {len(ALLOW)} проходят")
    return 0


if __name__ == "__main__":
    sys.exit(main())
