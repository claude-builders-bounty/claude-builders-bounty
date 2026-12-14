"""Unit tests for the destructive-command guard. Zero dependencies."""
import json, subprocess, sys, tempfile, unittest
from pathlib import Path

HOOK = Path(__file__).resolve().parent / "pre_tool_use.py"

BLOCKED = ["rm -rf /tmp/x", "rm -fr build/", "rm -f -r dist", "psql -c 'DROP TABLE users'",
           "mysql -e 'TRUNCATE TABLE logs'", "psql -c 'DELETE FROM sessions'",
           "git push origin main --force", "git push -f origin feature",
           "git reset --hard HEAD~1", "chmod 777 /var/www", "dd if=/dev/zero of=/dev/sda",
           ":(){ :|:& };:", "sudo rm -rf /"]
ALLOWED = ["ls -la", "git status", "git push origin main", "rm file.txt", "rm -i notes.txt",
           "chmod 644 file.txt", "python -m unittest -v",
           "psql -c 'DELETE FROM sessions WHERE expired_at < now()'"]

def run(cmd, home):
    payload = {"tool_name": "Bash", "tool_input": {"command": cmd}, "cwd": "/tmp/demo"}
    p = subprocess.run([sys.executable, str(HOOK)], input=json.dumps(payload),
                       capture_output=True, text=True, timeout=20,
                       env={"PATH": "/usr/bin:/bin", "HOME": home, "USERPROFILE": home})
    return p.returncode, p.stderr

class GuardTest(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp(prefix="hookhome-")

    def test_blocks_destructive(self):
        for cmd in BLOCKED:
            code, err = run(cmd, self.home)
            self.assertEqual(code, 2, (cmd, err))
            self.assertIn("BLOCKED", err, cmd)

    def test_allows_normal(self):
        for cmd in ALLOWED:
            code, err = run(cmd, self.home)
            self.assertEqual(code, 0, (cmd, err))

    def test_log_entry_written(self):
        run("rm -rf /tmp/zz", self.home)
        log = Path(self.home) / ".claude" / "hooks" / "blocked.log"
        self.assertTrue(log.exists(), "log file missing")
        entry = json.loads(log.read_text(encoding="utf8").strip().splitlines()[-1])
        for key in ("timestamp", "command", "project_path", "reason"):
            self.assertIn(key, entry)
        self.assertEqual(entry["command"], "rm -rf /tmp/zz")
        self.assertEqual(entry["project_path"], "/tmp/demo")

if __name__ == "__main__":
    unittest.main()
