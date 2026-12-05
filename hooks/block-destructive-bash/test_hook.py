import json
import subprocess
import sys
import os
import tempfile
import unittest

HOOK = os.path.join(os.path.dirname(__file__), "block_destructive.py")


def run_hook(tool_name, command):
    payload = {"tool_name": tool_name, "tool_input": {"command": command}}
    env = dict(os.environ)
    env["HOME"] = tempfile.mkdtemp()  # isolate log
    p = subprocess.run(
        [sys.executable, HOOK],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        env=env,
    )
    out = p.stdout.strip()
    data = json.loads(out) if out else {}
    decision = data.get("hookSpecificOutput", {}).get("permissionDecision")
    return decision, p.returncode


class TestHook(unittest.TestCase):
    def test_blocks_rm_rf(self):
        d, _ = run_hook("Bash", "rm -rf /tmp/foo")
        self.assertEqual(d, "deny")

    def test_blocks_rm_fr(self):
        d, _ = run_hook("Bash", "rm -fr /tmp/foo")
        self.assertEqual(d, "deny")

    def test_blocks_drop_table(self):
        d, _ = run_hook("Bash", "psql -c 'DROP TABLE users;'")
        self.assertEqual(d, "deny")

    def test_blocks_truncate(self):
        d, _ = run_hook("Bash", "mysql -e 'TRUNCATE TABLE logs'")
        self.assertEqual(d, "deny")

    def test_blocks_delete_without_where(self):
        d, _ = run_hook("Bash", "sqlite3 db 'DELETE FROM users'")
        self.assertEqual(d, "deny")

    def test_allows_delete_with_where(self):
        d, _ = run_hook("Bash", "sqlite3 db 'DELETE FROM users WHERE id=1'")
        self.assertEqual(d, "allow")

    def test_blocks_force_push(self):
        d, _ = run_hook("Bash", "git push --force origin main")
        self.assertEqual(d, "deny")

    def test_blocks_force_push_short(self):
        d, _ = run_hook("Bash", "git push -f origin main")
        self.assertEqual(d, "deny")

    def test_allows_normal_rm(self):
        d, _ = run_hook("Bash", "rm file.txt")
        self.assertEqual(d, "allow")

    def test_allows_ls(self):
        d, _ = run_hook("Bash", "ls -la")
        self.assertEqual(d, "allow")

    def test_allows_git_status(self):
        d, _ = run_hook("Bash", "git status")
        self.assertEqual(d, "allow")

    def test_non_bash_tool_allowed(self):
        d, _ = run_hook("Read", "anything")
        self.assertEqual(d, "allow")

    def test_logs_blocked_attempt(self):
        home = tempfile.mkdtemp()
        payload = {"tool_name": "Bash", "tool_input": {"command": "rm -rf /x"}}
        env = dict(os.environ)
        env["HOME"] = home
        subprocess.run([sys.executable, HOOK], input=json.dumps(payload),
                       capture_output=True, text=True, env=env)
        log = os.path.join(home, ".claude", "hooks", "blocked.log")
        self.assertTrue(os.path.exists(log))
        with open(log) as f:
            content = f.read()
        self.assertIn("rm -rf", content)



    def test_allows_force_with_lease(self):
        d, _ = run_hook("Bash", "git push --force-with-lease origin main")
        self.assertEqual(d, "allow")

    def test_blocks_rm_recursive_long(self):
        d, _ = run_hook("Bash", "rm --recursive --force /tmp/foo")
        self.assertEqual(d, "deny")

    def test_blocks_rm_r_f_separate(self):
        d, _ = run_hook("Bash", "rm -r -f /tmp/foo")
        self.assertEqual(d, "deny")

    def test_blocks_wrapped_rm(self):
        d, _ = run_hook("Bash", 'bash -c "rm -rf /tmp/foo"')
        self.assertEqual(d, "deny")

    def test_blocks_wrapped_drop(self):
        d, _ = run_hook("Bash", "sh -c 'DROP TABLE users'")
        self.assertEqual(d, "deny")

    def test_blocks_delete_from_multi_statement_no_where(self):
        d, _ = run_hook("Bash", "sqlite3 db 'DELETE FROM a; SELECT * FROM b WHERE x=1'")
        self.assertEqual(d, "deny")

    def test_allows_normal_git_push(self):
        d, _ = run_hook("Bash", "git push origin main")
        self.assertEqual(d, "allow")

    def test_blocks_eval_rm(self):
        d, _ = run_hook("Bash", 'eval "rm -rf /tmp/foo"')
        self.assertEqual(d, "deny")

if __name__ == "__main__":
    unittest.main()
