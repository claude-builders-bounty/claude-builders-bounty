import tempfile
import subprocess
import unittest
from pathlib import Path
from changelog import category, generate

class Tests(unittest.TestCase):

    def test_added(self):
        self.assertEqual(
            category("feat: audio engine"), "Added"
        )

    def test_fixed(self):
        self.assertEqual(
            category("fix: memory leak"), "Fixed"
        )

    def test_changed(self):
        self.assertEqual(
            category("refactor: core"), "Changed"
        )

    def test_removed(self):
        self.assertEqual(
            category("remove: old engine"), "Removed"
        )

    def test_scoped(self):
        self.assertEqual(
            category("fix(api): timeout"), "Fixed"
        )

    def test_repository(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)

            def git(*args):
                subprocess.run(
                    ["git", "-C", tmp, *args],
                    check=True,
                    capture_output=True
                )

            git("init")
            git("config", "user.name", "Test")
            git("config", "user.email", "test@example.invalid")

            git("commit", "--allow-empty",
                "-m", "Initial release")
            git("tag", "v1.0")

            for message in [
                "feat: new engine",
                "fix: memory leak",
                "refactor: core",
                "remove: old module"
            ]:
                git("commit", "--allow-empty",
                    "-m", message)

            result = generate(repo)

            self.assertIn("v1.0", result)
            self.assertNotIn("Initial release", result)

            for message in [
                "feat: new engine",
                "fix: memory leak",
                "refactor: core",
                "remove: old module"
            ]:
                self.assertIn(message, result)

if __name__ == "__main__":
    unittest.main(verbosity=2)
