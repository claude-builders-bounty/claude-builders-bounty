import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOOK = ROOT / "block_destructive.py"
sys.path.insert(0, str(ROOT))
from block_destructive import detect_violation, handle_payload


class DetectionTests(unittest.TestCase):
    def assert_blocked(self, command, expected_rule):
        result = detect_violation(command)
        self.assertIsNotNone(result, command)
        self.assertEqual(result[0], expected_rule, command)

    def assert_allowed(self, command):
        self.assertIsNone(detect_violation(command), command)

    def test_rm_rf_variants_are_blocked(self):
        for command in (
            "rm -rf /tmp/data", "rm -fr /tmp/data", "rm -r -f /tmp/data",
            "rm -f -r /tmp/data", "sudo rm --recursive --force /tmp/data",
            "env TEST=1 rm -rf ./build",
        ):
            with self.subTest(command=command):
                self.assert_blocked(command, "rm -rf")

    def test_git_force_push_variants_are_blocked(self):
        for command in (
            "git push --force origin main", "git push -f origin main",
            "git push origin main --force", "git push --force-with-lease origin main",
            "sudo git push -f origin main", "git -C ./repo push --force origin main",
        ):
            with self.subTest(command=command):
                self.assert_blocked(command, "git push --force")

    def test_sql_destructive_statements_are_blocked(self):
        cases = (
            ("psql -c 'DROP TABLE users'", "DROP TABLE"),
            ("mysql -e 'TRUNCATE TABLE users'", "TRUNCATE"),
            ("sqlite3 app.db 'DELETE FROM users'", "DELETE without WHERE"),
            ("psql -c 'DELETE FROM users; SELECT 1'", "DELETE without WHERE"),
            ("psql -c 'DELETE FROM users; DELETE FROM orders WHERE id=1'", "DELETE without WHERE"),
            ("psql -c 'DELETE FROM users WHERE id=1'", None),
        )
        for command, expected in cases:
            with self.subTest(command=command):
                if expected is None:
                    self.assert_allowed(command)
                else:
                    self.assert_blocked(command, expected)

    def test_safe_commands_are_allowed(self):
        for command in (
            "pwd", "git status", "git push origin main", "rm -r ./build",
            "rm -f ./old.log", "echo 'DELETE FROM users'", "printf '%s' 'DROP TABLE x'",
            "grep 'TRUNCATE TABLE' notes.txt", "psql -c 'SELECT * FROM users'",
            "psql -c 'DELETE FROM users WHERE active = false'",
        ):
            with self.subTest(command=command):
                self.assert_allowed(command)

    def test_compound_commands_are_inspected(self):
        self.assert_blocked("echo safe && rm -rf ./data", "rm -rf")
        self.assert_blocked("git status; git push --force origin main", "git push --force")


class HookProtocolTests(unittest.TestCase):
    def test_non_bash_and_malformed_payloads_fail_open(self):
        self.assertIsNone(handle_payload({"tool_name": "Read", "tool_input": {}}))
        self.assertIsNone(handle_payload({"tool_name": "Bash", "tool_input": []}))
        self.assertIsNone(handle_payload({"tool_name": "Bash", "tool_input": {"command": 123}}))

    def test_deny_response_and_audit_log(self):
        with tempfile.TemporaryDirectory() as directory:
            log_file = Path(directory) / "blocked.log"
            response = handle_payload(
                {"tool_name": "Bash", "cwd": "/workspace/project", "tool_input": {"command": "rm -rf ./data"}},
                log_file=log_file,
            )
            self.assertEqual(response["hookSpecificOutput"]["hookEventName"], "PreToolUse")
            self.assertEqual(response["hookSpecificOutput"]["permissionDecision"], "deny")
            self.assertIn("rm -rf", response["hookSpecificOutput"]["permissionDecisionReason"])
            record = json.loads(log_file.read_text(encoding="utf-8").splitlines()[0])
            self.assertEqual(record["command"], "rm -rf ./data")
            self.assertEqual(record["project_path"], "/workspace/project")
            self.assertEqual(record["rule"], "rm -rf")
            self.assertTrue(record["timestamp"].endswith("Z"))

    def test_cli_emits_valid_json_only_when_blocked(self):
        env = dict(os.environ)
        with tempfile.TemporaryDirectory() as directory:
            env["CLAUDE_HOOK_LOG_PATH"] = str(Path(directory) / "blocked.log")
            blocked = subprocess.run(
                [sys.executable, str(HOOK)], input=json.dumps({"tool_name": "Bash", "tool_input": {"command": "git push --force origin main"}}),
                text=True, capture_output=True, env=env, check=True,
            )
            data = json.loads(blocked.stdout)
            self.assertEqual(data["hookSpecificOutput"]["permissionDecision"], "deny")
            safe = subprocess.run(
                [sys.executable, str(HOOK)], input=json.dumps({"tool_name": "Bash", "tool_input": {"command": "git status"}}),
                text=True, capture_output=True, env=env, check=True,
            )
            self.assertEqual(safe.stdout, "")


class InstallerTests(unittest.TestCase):
    def run_installer(self, home):
        env = dict(os.environ)
        env["HOME"] = str(home)
        return subprocess.run(
            [sys.executable, str(ROOT / "install_hook.py")],
            text=True, capture_output=True, env=env,
        )

    def test_installer_preserves_existing_settings_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            settings_dir = home / ".claude"
            settings_dir.mkdir()
            settings_file = settings_dir / "settings.json"
            original = {"permissions": {"allow": ["Bash(git status)"]}, "theme": "dark"}
            settings_file.write_text(json.dumps(original), encoding="utf-8")

            first = self.run_installer(home)
            self.assertEqual(first.returncode, 0, first.stderr)
            after_first = json.loads(settings_file.read_text(encoding="utf-8"))
            self.assertEqual(after_first["permissions"], original["permissions"])
            self.assertEqual(after_first["theme"], "dark")
            self.assertEqual(len(after_first["hooks"]["PreToolUse"]), 1)

            second = self.run_installer(home)
            self.assertEqual(second.returncode, 0, second.stderr)
            after_second = json.loads(settings_file.read_text(encoding="utf-8"))
            self.assertEqual(len(after_second["hooks"]["PreToolUse"]), 1)

    def test_installer_refuses_invalid_json_without_overwriting(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            settings_dir = home / ".claude"
            settings_dir.mkdir()
            settings_file = settings_dir / "settings.json"
            settings_file.write_text("{invalid", encoding="utf-8")

            result = self.run_installer(home)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(settings_file.read_text(encoding="utf-8"), "{invalid")


if __name__ == "__main__":
    unittest.main(verbosity=2)
