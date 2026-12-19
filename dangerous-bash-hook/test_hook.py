#!/usr/bin/env python3
"""Self-test: feed PreToolUse payloads to the hook, assert exit codes."""
import json, os, subprocess, sys, tempfile

HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "block_dangerous_bash.py")

BLOCK = [
    "rm -rf /tmp/x", "rm -fr build", "rm -r -f build", "rm --recursive --force build",
    "sudo rm -rf /var/data", "psql -c 'DROP TABLE users'", "DROP DATABASE prod;",
    "git push --force origin main", "git push -f", "git push origin main --force",
    "TRUNCATE TABLE sessions", "truncate users",
    "psql -c \"DELETE FROM users;\"", "DELETE FROM sessions",
    # Spec-literal: the words DROP TABLE block even in prose. A safety hook
    # errs on the block side; documented in README.
    "echo drop table of contents",
]
PASS = [
    "ls -la", "git push origin main", "git push --force-with-lease",
    "git push --follow-tags origin v1", "rm file.txt", "rm -r build",
    "DELETE FROM users WHERE id = 7;", "git status", "npm run build",
    "truncate -s 0 app.log",
]

def run(command, tool="Bash"):
    payload = {"tool_name": tool, "tool_input": {"command": command}, "cwd": "/tmp/proj"}
    env = dict(os.environ, HOME=tempfile.mkdtemp(prefix="hooktest-"))
    r = subprocess.run([sys.executable, HOOK], input=json.dumps(payload),
                       capture_output=True, text=True, env=env)
    log = os.path.join(env["HOME"], ".claude/hooks/blocked.log")
    return r.returncode, r.stderr, (open(log).read() if os.path.exists(log) else "")

fails = 0
for c in BLOCK:
    code, err, log = run(c)
    ok = code == 2 and "Blocked" in err and "| /tmp/proj |" in log
    print(("PASS block " if ok else "FAIL block ") + repr(c) + f" -> {code}")
    fails += 0 if ok else 1
for c in PASS:
    code, err, log = run(c)
    ok = code == 0 and not log
    print(("PASS allow " if ok else "FAIL allow ") + repr(c) + f" -> {code}")
    fails += 0 if ok else 1

code, err, log = run("rm -rf /", tool="Read")
print(("PASS non-Bash ignored" if code == 0 else "FAIL non-Bash") )
fails += 0 if code == 0 else 1

print("FAILURES:", fails)
sys.exit(1 if fails else 0)
