"""Offline checks. Commands are only JSON strings, never evaluated."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

blocked = [
    "rm -rf build", "sudo /bin/rm -fR tmp", "rm --recursive --force tmp",
    "true && rm -r -f dir", "pwd\nrm -rf dir", "bash -c 'rm -rf tmp'",
    "git push origin main --force", "git push -f", "DROP TABLE users;",
    'psql -c "drop table users;"', 'mysql -e "TRUNCATE table users"',
    "TRUNCATE users", "DELETE FROM t", 'sqlite3 db "delete from t; select * from t where x"',
    'psql -c "delete from t /* WHERE */"', 'psql -c "delete from t -- where x"',
]
allowed = [
    "ls -la", "git push", "git push --force-with-lease", "rm -f file", "rm -r folder",
    "echo 'rm -rf build'", "grep 'DROP TABLE' schema.sql", "truncate -s 0 log",
    'psql -c "delete from users where id=4"', "echo hello && git status",
    'sqlite3 db "select * from t"', "rm -- -rf",
]
with tempfile.TemporaryDirectory() as home:
    env = dict(os.environ, HOME=home, USERPROFILE=home)
    root = Path(home) / ".claude"
    root.mkdir()
    settings = root / "settings.json"
    settings.write_text('{"hooks":{"Stop":[]},"keep":true}')
    for _ in range(2):
        subprocess.run([sys.executable, "bash_guard.py", "--install"], env=env, check=True)
    cfg = json.loads(settings.read_text())
    assert cfg["keep"] and cfg["hooks"]["Stop"] == []
    assert len(cfg["hooks"]["PreToolUse"]) == 1
    for command in blocked + allowed:
        event = {"cwd": "/project", "tool_name": "Bash", "tool_input": {"command": command}}
        result = subprocess.run([sys.executable, root / "hooks/bash_guard.py"],
                                env=env, text=True, input=json.dumps(event), capture_output=True)
        assert result.returncode == (2 if command in blocked else 0), (command, result.stderr)
        assert ("Blocked Bash command:" in result.stderr) == (command in blocked)
    rows = [json.loads(line) for line in (root / "hooks/blocked.log").read_text().splitlines()]
    assert [r["command"] for r in rows] == blocked
    assert all(r["timestamp"].endswith("+00:00") and r["project"] == "/project" for r in rows)
    print(f"Passed: {len(blocked)} blocked, {len(allowed)} allowed, audit log and repeat install")
