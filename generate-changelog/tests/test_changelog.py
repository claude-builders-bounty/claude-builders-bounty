"""Tests for generate_changelog.py. Runnable with pytest or plain python3."""

import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import generate_changelog as gc


def make_repo(tmp: Path) -> Path:
    repo = tmp / "repo"
    repo.mkdir()
    env = ["git", "-C", str(repo)]
    subprocess.run([*env, "init", "-q"], check=True)
    subprocess.run([*env, "config", "user.email", "t@example.com"], check=True)
    subprocess.run([*env, "config", "user.name", "Tester"], check=True)
    return repo


def commit(repo: Path, subject: str, body: str = "") -> None:
    with (repo / "f.txt").open("a", encoding="utf-8") as fh:
        fh.write(subject + "\n")
    subprocess.run(["git", "-C", str(repo), "add", "."], check=True)
    args = ["git", "-C", str(repo), "commit", "-q", "-m", subject]
    if body:
        args += ["-m", body]
    subprocess.run(args, check=True)


def test_categorize_conventional_and_verbs():
    assert gc.categorize("feat: add export", "", False)[0] == "Added"
    assert gc.categorize("fix(parser): handle empty input", "", False)[0] == "Fixed"
    assert gc.categorize("refactor: split module", "", False)[0] == "Changed"
    assert gc.categorize("Remove legacy flag", "", False)[0] == "Removed"
    assert gc.categorize("Add MCP tool annotations", "", False)[0] == "Added"
    assert gc.categorize("Fix uvx setup instructions", "", False)[0] == "Fixed"
    assert gc.categorize("Bump version to 0.1.1", "", False)[0] == "Changed"
    assert gc.categorize("random tidy", "", False)[0] == "Changed"


def test_breaking_detection():
    assert gc.categorize("feat!: drop v1 api", "", False)[2] is True
    assert gc.categorize("feat: new api", "BREAKING CHANGE: v1 gone", False)[2] is True
    assert gc.categorize("feat: new api", "", False)[2] is False


def test_since_last_tag_and_dedupe():
    with tempfile.TemporaryDirectory() as td:
        repo = make_repo(Path(td))
        commit(repo, "feat: initial")
        subprocess.run(["git", "-C", str(repo), "tag", "v1.0.0"], check=True)
        commit(repo, "Bump version to 1.0.1")
        commit(repo, "Bump version to 1.0.1")  # duplicate subject
        commit(repo, "Fix crash on empty file")
        out = gc.render_section(gc.collect(repo, "v1.0.0", "HEAD", False), None, False, None)
        assert "initial" not in out
        assert out.count("Bump version to 1.0.1") == 1
        assert "### Fixed" in out and "Fix crash on empty file" in out


def test_no_tags_fallback():
    with tempfile.TemporaryDirectory() as td:
        repo = make_repo(Path(td))
        commit(repo, "Add first feature")
        assert gc.last_tag(repo) is None
        out = gc.render_section(gc.collect(repo, None, "HEAD", False), None, False, None)
        assert "### Added" in out


def test_update_preserves_released_sections():
    with tempfile.TemporaryDirectory() as td:
        path = Path(td) / "CHANGELOG.md"
        path.write_text(
            "# Changelog\n\n## [Unreleased]\n\n### Added\n\n- old draft\n\n"
            "## [1.0.0] - 2026-01-01\n\n### Added\n\n- hand-written note, keep me\n",
            encoding="utf-8",
        )
        section = "## [Unreleased]\n\n### Fixed\n\n- new fix\n"
        result = gc.update_changelog(path, section, None, None, None)
        assert "hand-written note, keep me" in result
        assert "old draft" not in result
        assert "new fix" in result


def test_cli_dry_run():
    with tempfile.TemporaryDirectory() as td:
        repo = make_repo(Path(td))
        commit(repo, "feat: shiny thing")
        script = Path(__file__).resolve().parents[1] / "generate_changelog.py"
        proc = subprocess.run(
            [sys.executable, str(script), "--repo", str(repo), "--dry-run"],
            capture_output=True, text=True, check=True,
        )
        assert "## [Unreleased]" in proc.stdout
        assert "Shiny thing" in proc.stdout


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
            print(f"PASS {name}")
    print("all tests passed")
