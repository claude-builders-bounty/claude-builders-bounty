import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "changelog.sh"

class TestGenerateChangelog(unittest.TestCase):
    def _git(self, repo: Path, *args: str) -> str:
        res = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True)
        return res.stdout.strip()

    def test_generates_categorized_changelog_since_last_tag(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            self._git(repo, "init")
            self._git(repo, "config", "user.email", "dev@example.com")
            self._git(repo, "config", "user.name", "Test Dev")

            (repo / "app.py").write_text("print(1)\n", encoding="utf-8")
            self._git(repo, "add", ".")
            self._git(repo, "commit", "-m", "feat: initial release")
            self._git(repo, "tag", "v1.0.0")

            commits = [
                ("feat(cli): add JSON export flag", "f1.txt"),
                ("fix(parser): handle empty git tag gracefully", "f2.txt"),
                ("refactor(core): simplify commit grouping loop", "f3.txt"),
                ("remove: drop deprecated legacy flag", "f4.txt"),
            ]
            for msg, fname in commits:
                (repo / fname).write_text(msg + "\n", encoding="utf-8")
                self._git(repo, "add", fname)
                self._git(repo, "commit", "-m", msg)

            out_file = repo / "CHANGELOG.md"
            subprocess.run(["bash", str(SCRIPT), str(out_file), "v1.1.0"], cwd=str(repo), check=True)

            content = out_file.read_text(encoding="utf-8")
            self.assertIn("## [v1.1.0]", content)
            self.assertIn("(since `v1.0.0`)", content)
            self.assertNotIn("Initial release", content)
            self.assertIn("### Added\n- Add JSON export flag", content)
            self.assertIn("### Fixed\n- Handle empty git tag gracefully", content)
            self.assertIn("### Changed\n- Simplify commit grouping loop", content)
            self.assertIn("### Removed\n- Drop deprecated legacy flag", content)

if __name__ == "__main__":
    unittest.main()
