import json
import os
import sys
import tempfile
import subprocess
from pathlib import Path
from pre_tool_use_hook import inspect

cases = [
    ("rm -rf folder", True),
    ("rm -fr folder", True),
    ("rm -r -f folder", True),
    ("git push --force", True),
    ("DROP TABLE users", True),
    ("TRUNCATE TABLE users", True),
    ("DELETE FROM users", True),
    ("DELETE FROM users WHERE id=1", False),
    ("git status", False),
    ("git push origin main", False),
    ("ls -la", False),
    ("pwd", False),
    ("mkdir folder", False),
    ("python3 app.py", False),
    ("SELECT * FROM users", False)
]

for cmd, expected in cases:
    assert bool(inspect(cmd)) == expected, cmd
    print("PASS:", cmd)

with tempfile.TemporaryDirectory() as home:
    event = {
        "tool_name": "Bash",
        "tool_input": {"command": "rm -rf example"},
        "cwd": "/test/project"
    }

    result = subprocess.run(
        [sys.executable, "pre_tool_use_hook.py"],
        input=json.dumps(event),
        text=True,
        capture_output=True,
        env=dict(os.environ, HOME=home)
    )

    assert result.returncode == 2
    assert "BLOCKED:" in result.stderr

    log = Path(home) / ".claude/hooks/blocked.log"
    record = json.loads(log.read_text())
    assert record["timestamp"]
    assert record["project_path"] == "/test/project"
    assert record["command"] == "rm -rf example"

print("FUNCTIONAL TEST GROUPS PASSED: 16/16")
