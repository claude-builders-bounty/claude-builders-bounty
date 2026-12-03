import json, subprocess, sys, os
from pathlib import Path

HOOK = r"D:\ai\奇门专属\bounty\safe-bash\block_dangerous.py"
PY = r"D:\Python312\python.exe"

BLOCK = [
    "rm -rf /",
    "rm -rf ./build",
    "rm -rf node_modules",
    "git push --force origin main",
    "git push -f",
    "git reset --hard HEAD~3",
    "DROP TABLE users;",
    "sqlite3 app.db 'DROP TABLE users'",
    "TRUNCATE TABLE logs;",
    "DELETE FROM users;",
    "DELETE FROM users",
    "UPDATE users SET name='x';",
    "chmod -R 777 /",
    "mkfs.ext4 /dev/sda1",
    ":(){ :|:& };:",
]

ALLOW = [
    "ls -la",
    "rm file.txt",
    "rm -r build",
    "git push origin main",
    "git status",
    "DELETE FROM users WHERE id = 1;",
    "UPDATE users SET name='x' WHERE id = 2;",
    "SELECT * FROM users;",
    "echo restart",
    "npm test",
    "grep -r 'DROP TABLE' migrations/",
    "",
]

def run(cmd):
    payload = {"tool_name": "Bash", "tool_input": {"command": cmd}, "cwd": "D:/test"}
    p = subprocess.run([PY, "-X", "utf8", HOOK],
                       input=json.dumps(payload), text=True,
                       capture_output=True, encoding="utf-8")
    return p.returncode, (p.stderr or "").strip()

print("=" * 60)
print("应该拦住")
print("=" * 60)
ok = 0
for c in BLOCK:
    rc, err = run(c)
    blocked = rc == 2
    ok += blocked
    mark = "BLOCK" if blocked else "PASS !!"
    print(f"  [{mark:8s}] {c[:50]:<52} rc={rc}")
    if blocked and err:
        print(f"             → {err.splitlines()[0]}")

print()
print("=" * 60)
print("应该放行")
print("=" * 60)
ok2 = 0
for c in ALLOW:
    rc, err = run(c)
    allowed = rc == 0
    ok2 += allowed
    mark = "PASS" if allowed else "BLOCK !!"
    print(f"  [{mark:8s}] {c[:50]:<52} rc={rc}")

print()
total = len(BLOCK) + len(ALLOW)
print(f"结果: {ok}/{len(BLOCK)} 危险命令被拦, {ok2}/{len(ALLOW)} 正常命令放行  ({ok+ok2}/{total})")

log = Path.home() / ".claude" / "hooks" / "blocked.log"
if log.exists():
    lines = log.read_text(encoding="utf-8").strip().splitlines()
    print(f"\n日志已写 {len(lines)} 行，最后一行:")
    print("  " + lines[-1][:120])
