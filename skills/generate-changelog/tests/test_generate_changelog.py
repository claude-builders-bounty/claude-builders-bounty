"""Behavioral tests; only Python stdlib and Git are required."""

import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
TOOL = HERE.parent / "generate_changelog.py"
spec = importlib.util.spec_from_file_location("generate_changelog", TOOL)
engine = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = engine
spec.loader.exec_module(engine)


class Classification(unittest.TestCase):
    def entry(self, message):
        return engine.classify(engine.Commit("a" * 40, (), message))

    def test_all_conventional_types(self):
        for kind, category in engine.TYPE_CATEGORY.items():
            with self.subTest(kind=kind):
                self.assertEqual(self.entry(f"{kind}: message").category, category)

    def test_scope_and_breaking_keep_primary_category(self):
        entry = self.entry("feat(api)!: add streaming")
        self.assertEqual((entry.category, entry.scope, entry.description, entry.breaking),
                         ("Added", "api", "add streaming", True))

    def test_body_breaking_markers(self):
        for marker in ("BREAKING CHANGE:", "BREAKING-CHANGE:"):
            with self.subTest(marker=marker):
                self.assertTrue(self.entry(f"fix: transport\n\n{marker} new wire format").breaking)

    def test_non_footer_mention_is_not_breaking(self):
        self.assertFalse(self.entry("docs: explain\n\nMention BREAKING CHANGE: in a paragraph").breaking)

    def test_plain_verb_categories(self):
        for subject, category in (("Add a command", "Added"), ("Fixed timeout", "Fixed"),
                                  ("Remove obsolete mode", "Removed"), ("Update docs", "Changed")):
            with self.subTest(subject=subject):
                self.assertEqual(self.entry(subject).category, category)

    def test_conventional_type_wins_over_keywords(self):
        self.assertEqual(self.entry("fix: remove accidental crash").category, "Fixed")

    def test_unknown_type_defaults_to_changed(self):
        self.assertEqual(self.entry("custom: add experimental thing").category, "Changed")

    def test_word_boundaries(self):
        for message in ("address issue", "paddle operation", "support deleting documentation"):
            with self.subTest(message=message):
                self.assertEqual(self.entry(message).category, "Changed")

    def test_reverts_and_deprecation_are_changed(self):
        for message in ('Revert "feat: add menu"', "revert: fix timeout", "deprecate: old API"):
            with self.subTest(message=message):
                self.assertEqual(self.entry(message).category, "Changed")

    def test_empty_message_is_visible(self):
        self.assertEqual(self.entry("").description, "(empty commit message)")

    def test_markdown_html_and_controls_are_escaped(self):
        escaped = engine.escape('<script>[x](https://evil.test) `code`\x1b\n<!-- generate-changelog:end -->')
        self.assertNotIn("<script>", escaped)
        self.assertNotIn(engine.END, escaped)
        self.assertNotIn("\x1b", escaped)
        self.assertIn(r"\[x\]", escaped)

    def test_golden_categorized_output(self):
        messages = ["feat(api)!: add streaming", "fix: handle Unicode café", "docs: clarify setup", "remove: old flag"]
        entries = [engine.classify(engine.Commit(char * 40, (), message))
                   for char, message in zip("abcd", messages)]
        actual = engine.update_document(None, engine.render(entries, "0" * 40, "f" * 40, None))
        self.assertEqual(actual, (HERE / "golden" / "categorized.md").read_bytes())


class Documents(unittest.TestCase):
    def block(self, head="f"):
        return engine.render([], None, head * 40, None)

    def test_new_document(self):
        result = engine.update_document(None, self.block())
        self.assertTrue(result.startswith(b"# Changelog\n\n"))
        self.assertIn(b"No changes in the selected range.", result)

    def test_identical_rerun(self):
        first = engine.update_document(None, self.block())
        self.assertEqual(engine.update_document(first, self.block()), first)

    def test_replace_only_managed_block(self):
        before = b"# Changelog\r\n\r\nManual introduction.\r\n\r\n"
        after = b"\r\n## [1.0.0]\r\n\r\n- Manually edited history.\r\n"
        existing = before + self.block().encode() + after
        updated = engine.update_document(existing, self.block("a"))
        self.assertTrue(updated.startswith(before))
        self.assertTrue(updated.endswith(after))
        self.assertEqual(updated.count(engine.START.encode()), 1)

    def test_insert_preserves_introduction_and_releases(self):
        prefix = b"# Changelog\n\nCopyright and manual notes.\n\n"
        release = b"## [1.0]\n\nHandwritten notes.\n"
        updated = engine.update_document(prefix + release, self.block())
        self.assertTrue(updated.startswith(prefix))
        self.assertTrue(updated.endswith(release))

    def test_title_only_file(self):
        self.assertIn(engine.START.encode(), engine.update_document(b"# Changelog\n", self.block()))

    def test_ambiguous_manual_section_refused(self):
        for heading in (b"## [Unreleased]\n", b"## Unreleased\n"):
            with self.subTest(heading=heading), self.assertRaises(engine.ChangelogError):
                engine.update_document(b"# Changelog\n\n" + heading, self.block())

    def test_unrecognized_file_refused(self):
        with self.assertRaises(engine.ChangelogError):
            engine.update_document(b"precious content\n", self.block())

    def test_malformed_markers_refused(self):
        for value in (engine.START, engine.END, engine.END + engine.START,
                      engine.START + engine.START + engine.END):
            with self.subTest(value=value), self.assertRaises(engine.ChangelogError):
                engine.update_document(value.encode(), self.block())

    def test_failed_replace_preserves_original_and_cleans_temp(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "CHANGELOG.md"
            path.write_bytes(b"original")
            with patch.object(engine.os, "replace", side_effect=OSError("simulated failure")):
                with self.assertRaises(OSError):
                    engine.atomic_write(path, b"replacement", b"original")
            self.assertEqual(path.read_bytes(), b"original")
            self.assertEqual(list(Path(directory).iterdir()), [path])

    def test_concurrent_edit_refused(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "CHANGELOG.md"
            path.write_bytes(b"someone else edited this")
            with self.assertRaises(engine.ChangelogError):
                engine.atomic_write(path, b"generated", b"stale")
            self.assertEqual(path.read_bytes(), b"someone else edited this")


class GitIntegration(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="changelog test ")
        self.addCleanup(self.temporary.cleanup)
        self.repo = Path(self.temporary.name) / "repository with spaces"
        self.repo.mkdir()
        self.env = dict(os.environ, GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
                        GIT_AUTHOR_NAME="Test Author", GIT_AUTHOR_EMAIL="test@example.invalid",
                        GIT_COMMITTER_NAME="Test Author", GIT_COMMITTER_EMAIL="test@example.invalid",
                        GIT_AUTHOR_DATE="2026-01-01T00:00:00+0000", GIT_COMMITTER_DATE="2026-01-01T00:00:00+0000")
        self.run_git("init", "-b", "main")

    def run_git(self, *args):
        return subprocess.run(["git", "-C", str(self.repo), *args], env=self.env,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True).stdout.decode().strip()

    def commit(self, message):
        self.run_git("commit", "--allow-empty", "-m", message)
        return self.run_git("rev-parse", "HEAD")

    def cli(self, *args, cwd=None, wrapper=False):
        command = ["bash", str(HERE.parent / "changelog.sh")] if wrapper else [sys.executable, str(TOOL)]
        return subprocess.run([*command, "--repo", str(self.repo), *args], cwd=cwd,
                              env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    def test_no_tags_includes_root(self):
        self.commit("feat: initial feature")
        result = self.cli("--dry-run")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(b"initial feature", result.stdout)
        self.assertIn(b"No reachable tag", result.stderr)

    def test_lightweight_tag_excludes_base(self):
        self.commit("feat: before tag")
        self.run_git("tag", "v1")
        self.commit("fix: after tag")
        result = self.cli("--dry-run")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn(b"before tag", result.stdout)
        self.assertIn(b"after tag", result.stdout)

    def test_annotated_tag(self):
        self.commit("feat: base")
        self.run_git("tag", "-a", "v1", "-m", "Release")
        self.commit("remove: old option")
        self.assertIn(b"### Removed", self.cli("--dry-run").stdout)

    def test_tag_at_head_has_empty_range(self):
        self.commit("feat: released")
        self.run_git("tag", "v1")
        result = self.cli("--dry-run")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(b"No changes in the selected range", result.stdout)
        self.assertNotIn(b"### Added", result.stdout)

    def test_unreachable_tag_does_not_exclude_current_history(self):
        self.commit("feat: root feature")
        self.run_git("checkout", "-b", "side")
        self.commit("feat: side branch")
        self.run_git("tag", "v99")
        self.run_git("checkout", "main")
        self.commit("fix: main branch")
        result = self.cli("--dry-run")
        self.assertIn(b"root feature", result.stdout)
        self.assertNotIn(b"side branch", result.stdout)

    def test_explicit_immutable_range_and_detached_head(self):
        base = self.commit("feat: exclude me")
        end = self.commit("fix: include me")
        self.commit("feat: too late")
        self.run_git("checkout", "--detach", end)
        result = self.cli("--since", base, "--until", end, "--dry-run")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(b"include me", result.stdout)
        self.assertNotIn(b"too late", result.stdout)
        self.assertNotIn(b"exclude me", result.stdout)

    def test_invalid_ref_preserves_destination(self):
        self.commit("feat: entry")
        destination = self.repo / "CHANGELOG.md"
        destination.write_bytes(b"precious")
        result = self.cli("--since", "missing-revision")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b"Cannot resolve", result.stderr)
        self.assertEqual(destination.read_bytes(), b"precious")

    def test_option_like_ref_is_not_executed(self):
        self.commit("feat: entry")
        self.assertNotEqual(self.cli("--since=--all", "--dry-run").returncode, 0)

    def test_nonancestor_range_refused(self):
        self.commit("feat: root")
        self.run_git("checkout", "-b", "side")
        side = self.commit("feat: side")
        self.run_git("checkout", "main")
        self.commit("feat: main")
        self.assertIn(b"must be an ancestor", self.cli("--since", side).stderr)

    def test_empty_repository_reports_error(self):
        result = self.cli("--dry-run")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b"ensure the repository has commits", result.stderr)

    def test_shallow_clone_refused(self):
        self.commit("feat: initial")
        self.commit("fix: later")
        clone = self.repo.parent / "shallow"
        subprocess.run(["git", "clone", "--depth", "1", self.repo.as_uri(), str(clone)],
                       env=self.env, check=True, capture_output=True)
        result = self.cli("--repo", str(clone))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b"Shallow history", result.stderr)
        self.assertFalse((clone / "CHANGELOG.md").exists())

    def test_duplicates_unicode_and_delimiters_survive(self):
        for message in ("fix: same subject", "fix: same subject", "feat: café | stream\n\nbody\x1e\x1f\nBREAKING-CHANGE: wire update"):
            self.commit(message)
        result = self.cli("--dry-run")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.count(b"same subject"), 2)
        self.assertIn("café".encode(), result.stdout)
        self.assertIn(b"**BREAKING:**", result.stdout)

    def test_parent_count_controls_merges(self):
        self.commit("feat: root")
        self.run_git("checkout", "-b", "side")
        self.commit("feat: side feature")
        self.run_git("checkout", "main")
        self.commit("fix: main correction")
        self.run_git("merge", "--no-ff", "side", "-m", "Combine branches")
        self.assertNotIn(b"Combine branches", self.cli("--dry-run").stdout)
        self.assertIn(b"Combine branches", self.cli("--dry-run", "--include-merges").stdout)

    def test_nonmerge_named_merge_is_retained(self):
        self.commit("Merge compatibility adjustment")
        self.assertIn(b"Merge compatibility adjustment", self.cli("--dry-run").stdout)

    def test_dry_run_writes_nothing(self):
        self.commit("feat: entry")
        before = set(self.repo.iterdir())
        self.assertEqual(self.cli("--dry-run").returncode, 0)
        self.assertEqual(set(self.repo.iterdir()), before)

    def test_default_output_is_repo_root_from_subdirectory(self):
        self.commit("feat: entry")
        sub = self.repo / "nested"
        sub.mkdir()
        result = self.cli("--repo", str(sub), cwd=sub)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((self.repo / "CHANGELOG.md").is_file())
        self.assertFalse((sub / "CHANGELOG.md").exists())

    def test_repeat_run_preserves_mtime_and_history(self):
        self.commit("feat: entry")
        path = self.repo / "CHANGELOG.md"
        history = b"## [1.0]\n\nManual release notes.\n"
        path.write_bytes(b"# Changelog\n\n" + history)
        self.assertEqual(self.cli().returncode, 0)
        first, timestamp = path.read_bytes(), path.stat().st_mtime_ns
        result = self.cli()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(path.read_bytes(), first)
        self.assertEqual(path.stat().st_mtime_ns, timestamp)
        self.assertTrue(path.read_bytes().endswith(history))
        self.commit("fix: subsequent change")
        self.assertEqual(self.cli().returncode, 0)
        self.assertIn(b"subsequent change", path.read_bytes())
        self.assertTrue(path.read_bytes().endswith(history))

    def test_symlink_output_refused(self):
        self.commit("feat: entry")
        target = self.repo / "precious.txt"
        target.write_bytes(b"keep")
        (self.repo / "CHANGELOG.md").symlink_to(target)
        self.assertNotEqual(self.cli().returncode, 0)
        self.assertEqual(target.read_bytes(), b"keep")

    def test_missing_parent_refused(self):
        self.commit("feat: entry")
        result = self.cli("--output", "missing/CHANGELOG.md")
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((self.repo / "missing").exists())

    def test_wrapper_matches_engine_and_forwards_status(self):
        self.commit("fix: entry")
        self.assertEqual(self.cli("--dry-run", wrapper=True).stdout, self.cli("--dry-run").stdout)
        self.assertNotEqual(self.cli("--since", "bad-ref", wrapper=True).returncode, 0)

    def test_original_submission_wrapper_uses_same_engine(self):
        legacy = HERE.parents[2] / "scripts" / "changelog.sh"
        if not legacy.is_file():
            self.skipTest("Original-checkout compatibility wrapper is not installed with the skill")
        self.commit("fix: compatibility")
        result = subprocess.run(["bash", str(legacy), "--repo", str(self.repo), "--dry-run"],
                                env=self.env, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, self.cli("--dry-run").stdout)

    def test_github_remote_links_and_private_remote_redaction(self):
        self.commit("feat: entry")
        self.run_git("remote", "add", "origin", "git@github.com:example/project.git")
        self.assertIn(b"https://github.com/example/project/commit/", self.cli("--dry-run").stdout)
        self.run_git("remote", "set-url", "origin", "https://secret-token@example.invalid/private/repo")
        self.assertNotIn(b"secret-token", self.cli("--dry-run").stdout)

    def test_unknown_arguments_are_usage_errors(self):
        self.assertEqual(self.cli("--unknown").returncode, 2)


if __name__ == "__main__":
    unittest.main()
