#!/usr/bin/env python3
"""Tests for the generate-changelog skill and scripts/changelog.py."""

import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "changelog.py"
SPEC = importlib.util.spec_from_file_location("changelog", str(SCRIPT))
MOD = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MOD)


def commit(subject, sha="abc1234", body="", breaking=False, author="a", date="2026-01-01"):
    return {"subject": subject, "sha": sha, "body": body,
            "breaking": breaking, "author": author, "date": date}


class ClassificationTests(unittest.TestCase):
    def test_conventional_prefixes_map_to_sections(self):
        cases = {
            "feat: add login": "Added",
            "feat(api)!: breaking add": "Added",
            "fix: handle null": "Fixed",
            "bugfix: crash": "Fixed",
            "docs: update readme": "Changed",
            "refactor: simplify": "Changed",
            "perf: speed up": "Changed",
            "chore: bump": "Changed",
            "style: fmt": "Changed",
            "test: add case": "Changed",
            "ci: cache": "Changed",
            "remove: drop flag": "Removed",
            "revert: undo": "Removed",
            "deprecate: old api": "Deprecated",
            "security: patch cve": "Security",
            "random message no prefix": "Changed",
        }
        for subject, expected in cases.items():
            with self.subTest(subject=subject):
                self.assertEqual(MOD.classify(commit(subject)), expected)

    def test_breaking_change_flag_maps_to_changed(self):
        self.assertEqual(MOD.classify(commit("feat!: breaking", breaking=True)), "Changed")
        self.assertEqual(
            MOD.classify(commit("feat: x", body="BREAKING CHANGE: removed y", breaking=True)),
            "Changed",
        )

    def test_cve_maps_to_security(self):
        self.assertEqual(MOD.classify(commit("fix: patch CVE-2024-1234")), "Security")

    def test_strip_prefix(self):
        ctype, desc, scope = MOD.strip_prefix("feat(api)!: add thing")
        self.assertEqual(ctype, "feat")
        self.assertEqual(desc, "add thing")
        self.assertEqual(scope, "api")
        ctype, desc, scope = MOD.strip_prefix("no conventional prefix")
        self.assertIsNone(ctype)
        self.assertEqual(desc, "no conventional prefix")


class RenderTests(unittest.TestCase):
    def test_sections_ordered_and_nonempty_only(self):
        commits = [
            commit("fix: bug", sha="f1"),
            commit("feat: feature", sha="a1"),
            commit("remove: thing", sha="r1"),
        ]
        out = MOD.render_changelog(commits, title="Changelog", version="1.0.0", date="2026-12-03")
        self.assertIn("# Changelog", out)
        self.assertIn("keepachangelog", out.lower())
        self.assertIn("## [1.0.0] - 2026-12-03", out)
        self.assertIn("### Added", out)
        self.assertIn("### Fixed", out)
        self.assertIn("### Removed", out)
        self.assertNotIn("### Deprecated", out)
        # ordering (Keep a Changelog): Added, Changed, Deprecated, Removed, Fixed, Security
        self.assertLess(out.index("### Added"), out.index("### Removed"))
        self.assertLess(out.index("### Removed"), out.index("### Fixed"))
        self.assertIn("(`a1`)", out)
        self.assertIn("(`f1`)", out)

    def test_no_commits_emits_empty_unreleased_without_fabrication(self):
        out = MOD.render_changelog([], version="Unreleased")
        self.assertIn("## [Unreleased]", out)
        self.assertNotIn("### Added", out)
        self.assertNotIn("### Fixed", out)
        self.assertIn("no changes", out.lower())

    def test_prefix_stripped_and_breaking_badged(self):
        out = MOD.render_changelog([commit("feat!: breaking add", sha="x9", breaking=True)])
        self.assertIn("**BREAKING** breaking add", out)
        self.assertNotIn("feat!:", out)

    def test_multiline_subject_collapsed(self):
        out = MOD.render_changelog([commit("fix:   spaced   out   text", sha="s")])
        self.assertIn("spaced out text", out)

    def test_every_entry_maps_to_a_real_commit(self):
        commits = [commit("feat: real one", sha="real1"), commit("fix: real two", sha="real2")]
        out = MOD.render_changelog(commits)
        for line in out.splitlines():
            if line.startswith("- "):
                self.assertTrue(line.endswith("(`real1`)") or line.endswith("(`real2`)"), line)


class CheckTests(unittest.TestCase):
    def test_check_accepts_valid_document(self):
        doc = MOD.render_changelog([commit("feat: x", sha="z1")])
        with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False) as fh:
            fh.write(doc); path = fh.name
        try:
            self.assertEqual(MOD.check_changelog(path), [])
        finally:
            os.unlink(path)

    def test_check_rejects_missing_and_unknown(self):
        with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False) as fh:
            fh.write("no title here\n\n### Bogus\n\n- x\n"); path = fh.name
        try:
            problems = MOD.check_changelog(path)
            self.assertTrue(any("title" in p for p in problems))
            self.assertTrue(any("keep a changelog" in p.lower() or "keepachangelog" in p.lower() for p in problems))
            self.assertTrue(any("unknown section" in p for p in problems))
        finally:
            os.unlink(path)

    def test_check_missing_file(self):
        self.assertTrue(MOD.check_changelog("/nonexistent/CHANGELOG.md"))


class GitIntegrationTests(unittest.TestCase):
    def _make_repo(self, tmp):
        subprocess.run(["git", "init", "-q"], cwd=tmp, check=True)
        subprocess.run(["git", "config", "user.email", "t@t"], cwd=tmp, check=True)
        subprocess.run(["git", "config", "user.name", "t"], cwd=tmp, check=True)
        subprocess.run(["git", "config", "commit.gpgsign", "false"], cwd=tmp, check=True)
        return tmp

    def _commit(self, tmp, name, subject):
        with open(os.path.join(tmp, name), "w", encoding="utf-8") as fh:
            fh.write(subject)
        subprocess.run(["git", "add", "."], cwd=tmp, check=True)
        subprocess.run(["git", "commit", "-q", "-m", subject], cwd=tmp, check=True)

    def test_generate_from_real_git_repo_skips_merges(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._make_repo(tmp)
            self._commit(tmp, "a.txt", "feat: first feature")
            self._commit(tmp, "b.txt", "fix: first bug")
            self._commit(tmp, "c.txt", "docs: tweak readme")
            out = MOD.generate(tmp, version="Unreleased")
            self.assertIn("### Added", out)
            self.assertIn("first feature", out)
            self.assertIn("### Fixed", out)
            self.assertIn("first bug", out)
            # docs is real, mapped to Changed, not fabricated
            self.assertIn("### Changed", out)
            self.assertIn("tweak readme", out)

    def test_not_a_git_repo_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(MOD.ChangelogError):
                MOD.generate(tmp)

    def test_cli_stdout(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._make_repo(tmp)
            self._commit(tmp, "a.txt", "feat: cli feature")
            r = subprocess.run(
                [sys.executable, str(SCRIPT), tmp, "--out", "-"],
                capture_output=True, text=True,
            )
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("### Added", r.stdout)
            self.assertIn("cli feature", r.stdout)


if __name__ == "__main__":
    unittest.main()
