#!/usr/bin/env python3
"""Tests for block-destructive.py — covers every acceptance criterion of bounty #3."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HOOK = Path(__file__).parent / "block-destructive.py"


def run_hook(command: str, tool_name: str = "Bash", cwd: str = "/tmp/proj"):
    """Feed a PreToolUse payload to the hook and return (exit_code, stderr)."""
    payload = json.dumps({"tool_name": tool_name, "tool_input": {"command": command}, "cwd": cwd})
    proc = subprocess.run(
        [sys.executable, str(HOOK)],
        input=payload,
        capture_output=True,
        text=True,
    )
    return proc.returncode, proc.stderr


class TestBlockDestructive(unittest.TestCase):
    def test_blocks_rm_rf(self):
        code, err = run_hook("rm -rf /")
        self.assertEqual(code, 2)
        self.assertIn("BLOCKED", err)

    def test_blocks_rm_fr_variant(self):
        code, _ = run_hook("rm -fr /tmp/x")
        self.assertEqual(code, 2)

    def test_blocks_rm_recursive_long(self):
        code, _ = run_hook("rm --recursive --force /tmp/x")
        self.assertEqual(code, 2)

    def test_blocks_drop_table(self):
        code, err = run_hook('psql -c "DROP TABLE users"')
        self.assertEqual(code, 2)
        self.assertIn("DROP TABLE", err)

    def test_blocks_truncate(self):
        code, _ = run_hook('mysql -e "TRUNCATE TABLE logs"')
        self.assertEqual(code, 2)

    def test_blocks_git_push_force(self):
        code, _ = run_hook("git push --force origin main")
        self.assertEqual(code, 2)

    def test_blocks_git_push_short_f(self):
        code, _ = run_hook("git push -f origin main")
        self.assertEqual(code, 2)

    def test_blocks_delete_from_no_where(self):
        code, err = run_hook('mysql -e "DELETE FROM users"')
        self.assertEqual(code, 2)
        self.assertIn("WHERE", err)

    def test_allows_delete_from_with_where(self):
        code, _ = run_hook('mysql -e "DELETE FROM users WHERE id=1"')
        self.assertEqual(code, 0)

    def test_allows_normal_command(self):
        code, _ = run_hook("ls -la")
        self.assertEqual(code, 0)

    def test_allows_git_status(self):
        code, _ = run_hook("git status")
        self.assertEqual(code, 0)

    def test_allows_non_bash_tool(self):
        code, _ = run_hook("anything", tool_name="Read")
        self.assertEqual(code, 0)

    def test_allows_empty_command(self):
        code, _ = run_hook("")
        self.assertEqual(code, 0)

    def test_allows_invalid_json(self):
        proc = subprocess.run([sys.executable, str(HOOK)], input="not json", capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0)

    def test_logs_blocked_attempt(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "blocked.log"
            env = dict(os.environ, CLAUDE_HOOK_BLOCK_LOG=str(log))
            payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": "rm -rf /"}, "cwd": "/tmp/proj"})
            subprocess.run([sys.executable, str(HOOK)], input=payload, capture_output=True, text=True, env=env)
            self.assertTrue(log.exists())
            content = log.read_text()
            self.assertIn("BLOCKED", content)
            self.assertIn("rm -rf /", content)
            self.assertIn("/tmp/proj", content)

    def test_case_insensitive(self):
        code, _ = run_hook("DROP TABLE Users")
        self.assertEqual(code, 2)

    def test_extra_whitespace(self):
        code, _ = run_hook("rm   -rf    /")
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
