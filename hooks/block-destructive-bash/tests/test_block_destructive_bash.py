import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HOOK_SCRIPT = Path(__file__).resolve().parents[1] / "block_destructive_bash.py"


def run_hook(command: str, log_file: Path, cwd: str = "/tmp/demo-project") -> subprocess.CompletedProcess:
    payload = json.dumps(
        {
            "hook_event_name": "PreToolUse",
            "tool_name": "Bash",
            "cwd": cwd,
            "tool_input": {"command": command},
        }
    )
    env = {"PATH": "/usr/bin:/bin", "CLAUDE_BLOCKED_LOG": str(log_file)}
    return subprocess.run(
        [sys.executable, str(HOOK_SCRIPT)],
        input=payload,
        text=True,
        capture_output=True,
        env=env,
        check=False,
    )


class TestBlockDestructiveBash(unittest.TestCase):
    def test_blocks_destructive_commands_and_logs(self):
        cases = [
            ("rm -rf /var/www", "rm_rf"),
            ("rm -fr ./build", "rm_rf"),
            ("rm --recursive --force dist/", "rm_rf"),
            ("psql -c 'DROP TABLE users;'", "drop_table"),
            ("mysql -e 'drop database prod'", "drop_table"),
            ("git push --force origin main", "git_push_force"),
            ("git push origin main -f", "git_push_force"),
            ("psql -c 'TRUNCATE TABLE audit_logs;'", "truncate"),
            ("sqlite3 app.db 'DELETE FROM sessions;'", "delete_without_where"),
        ]
        for dangerous_cmd, expected_rule in cases:
            with self.subTest(cmd=dangerous_cmd):
                with tempfile.TemporaryDirectory() as tmp:
                    log_file = Path(tmp) / "blocked.log"
                    res = run_hook(dangerous_cmd, log_file, cwd="/workspace/acme")
                    self.assertEqual(res.returncode, 2)
                    self.assertIn("BLOCKED", res.stderr)
                    self.assertIn(expected_rule, res.stderr)
                    out = json.loads(res.stdout)
                    self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
                    self.assertTrue(log_file.exists())
                    log_line = log_file.read_text(encoding="utf-8").strip()
                    self.assertIn("project=/workspace/acme", log_line)
                    self.assertIn(f"rule={expected_rule}", log_line)
                    self.assertIn(dangerous_cmd, log_line)

    def test_allows_normal_commands(self):
        safe_cmds = [
            "git status",
            "git push origin feature/login",
            "rm temp_file.txt",
            "sqlite3 app.db 'DELETE FROM sessions WHERE expired = 1;'",
            "python3 -m unittest",
            "ls -la",
        ]
        for safe_cmd in safe_cmds:
            with self.subTest(cmd=safe_cmd):
                with tempfile.TemporaryDirectory() as tmp:
                    log_file = Path(tmp) / "blocked.log"
                    res = run_hook(safe_cmd, log_file)
                    self.assertEqual(res.returncode, 0)
                    self.assertEqual(res.stderr, "")
                    self.assertFalse(log_file.exists())


if __name__ == "__main__":
    unittest.main()
