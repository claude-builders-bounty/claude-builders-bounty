import unittest
import os
import json
import tempfile
from solution import is_dangerous, log_blocked_attempt

class TestHook(unittest.TestCase):
    def test_dangerous_commands(self):
        self.assertTrue(is_dangerous("rm -rf /"))
        self.assertTrue(is_dangerous("rm -fr /path"))
        self.assertTrue(is_dangerous("DROP TABLE users;"))
        self.assertTrue(is_dangerous("git push origin main --force"))
        self.assertTrue(is_dangerous("TRUNCATE TABLE logs;"))
        self.assertTrue(is_dangerous("DELETE FROM users;"))

    def test_safe_commands(self):
        self.assertFalse(is_dangerous("ls -la"))
        self.assertFalse(is_dangerous("git status"))
        self.assertFalse(is_dangerous("echo 'hello world'"))
        self.assertFalse(is_dangerous("DELETE FROM users WHERE id = 1;"))

    def test_logging(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            log_path = os.path.join(tmpdir, "blocked.log")
            log_blocked_attempt("rm -rf /tmp/foo", "/my/project", log_path)
            self.assertTrue(os.path.exists(log_path))
            with open(log_path, "r") as f:
                line = f.readline()
                data = json.loads(line)
                self.assertEqual(data["command"], "rm -rf /tmp/foo")
                self.assertEqual(data["project_path"], "/my/project")
                self.assertIn("timestamp", data)

if __name__ == '__main__':
    unittest.main()