#!/usr/bin/env python3
"""Tests for generate_changelog: python3 -m unittest discover -s tests -p 'test_*.py'"""

import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

import generate_changelog as gc  # noqa: E402

GIT = shutil.which("git")


def commit(subject, body="", sha="0123456789abcdef", author="Ada", date="2026-01-02"):
    return {
        "sha": sha,
        "short": sha[:7],
        "author": author,
        "date": date,
        "subject": subject,
        "body": body,
    }


def run_main(*argv):
    """Call main() in-process and return (exit code, stdout, stderr)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = gc.main(list(argv))
    return code, out.getvalue(), err.getvalue()


def force_rmtree(path):
    """Remove a test repo even when git left read-only object files behind."""

    def _retry(func, target, _exc):
        try:
            os.chmod(target, 0o700)
        except OSError:
            pass
        try:
            func(target)
        except OSError:
            pass

    # `onerror` was renamed to `onexc` in 3.12; both retry the failed call.
    kwargs = {"onexc": _retry} if sys.version_info >= (3, 12) else {"onerror": _retry}
    try:
        shutil.rmtree(path, **kwargs)
    except OSError:
        pass



class ClassifyTest(unittest.TestCase):
    def test_feat_with_scope(self):
        entry = gc.classify(commit("feat(api): add pagination"))
        self.assertEqual(entry["type"], "added")
        self.assertEqual(entry["scope"], "api")
        self.assertEqual(entry["desc"], "add pagination")
        self.assertFalse(entry["breaking"])

    def test_bang_marks_breaking(self):
        entry = gc.classify(commit("fix(core)!: drop node 18"))
        self.assertTrue(entry["breaking"])
        self.assertEqual(entry["type"], "fixed")

    def test_trailer_promotes_to_breaking(self):
        entry = gc.classify(
            commit("feat: new auth", "Body text\n\nBREAKING CHANGE: token format changed")
        )
        self.assertTrue(entry["breaking"])
        self.assertEqual(entry["breaking_note"], "token format changed")

    def test_merge_subjects_are_skipped(self):
        for subject in (
            "Merge pull request #12 from x/y",
            "Merge branch 'main' into dev",
            "Merge stable into main",
            "merge remote-tracking branch 'origin/x'",
        ):
            with self.subTest(subject=subject):
                self.assertIsNone(gc.classify(commit(subject)))

    def test_unknown_type_falls_back_to_other(self):
        self.assertEqual(gc.classify(commit("wip: half baked"))["type"], "other")

    def test_other_types_collapse_to_changed(self):
        for subject in ("docs: document flags", "refactor: split cli",
                        "chore: bump deps", "deps: bump foo", "perf: faster"):
            self.assertEqual(gc.classify(commit(subject))["type"], "changed")

    def test_removals_go_to_removed(self):
        self.assertEqual(gc.classify(commit("remove: drop legacy CLI"))["type"], "removed")
        self.assertEqual(gc.classify(commit("Remove the old API"))["type"], "removed")
        self.assertEqual(gc.classify(commit("fix: stop leaking fd"))["type"], "fixed")

    def test_heuristics_for_non_conventional_subjects(self):
        cases = {
            "Fix crash on login": "fixed",
            "Fixed the retry loop": "fixed",
            "Correct the redirect": "fixed",
            "Add retry": "added",
            "Implement backoff": "added",
            "Support unix sockets": "added",
            "Introduce a plugin hook": "added",
            "Remove old flag": "removed",
            "Drop Python 3.8": "removed",
            "Delete legacy shim": "removed",
            "Revert 'Add telemetry'": "removed",
            "Deprecate v1 API": "deprecated",
            "Change default timeout": "changed",
            "Update dependencies": "changed",
            "Improve error messages": "changed",
            "Bump deps": "changed",
            "Refactor the parser": "changed",
            "Tests for the new parser": "changed",
        }
        for subject, expected in cases.items():
            with self.subTest(subject=subject):
                entry = gc.classify(commit(subject))
                self.assertEqual(entry["type"], expected)
                self.assertTrue(entry["raw"])
                self.assertEqual(entry["desc"], subject)

    def test_conventional_alias_types(self):
        for subject, expected in {
            "hotfix: stop the leak": "fixed",
            "bugfix(parser): crash": "fixed",
            "add: retry helper": "added",
            "update: refresh deps": "changed",
            "deprecate: v1 API": "deprecated",
            "revert: telemetry": "removed",
        }.items():
            with self.subTest(subject=subject):
                entry = gc.classify(commit(subject))
                self.assertEqual(entry["type"], expected)
                self.assertFalse(entry["raw"])

    def test_heuristics_do_not_match_mid_word(self):
        self.assertEqual(gc.classify(commit("Prefix the output"))["type"], "other")
        self.assertEqual(gc.classify(commit("Address the comment"))["type"], "other")
        self.assertEqual(gc.classify(commit("Misc tweaks"))["type"], "other")

    def test_non_conventional_with_trailer_is_breaking(self):
        entry = gc.classify(commit("Rework config", "BREAKING CHANGE: env renamed"))
        self.assertEqual(entry["type"], "breaking")


class CollectTest(unittest.TestCase):
    def test_dedupes_identical_entries(self):
        grouped = gc.collect(
            [commit("fix: typo", sha="a" * 40), commit("fix: typo", sha="b" * 40)]
        )
        self.assertEqual(len(grouped["fixed"]), 1)

    def test_dedupes_ignoring_pr_number_and_case(self):
        grouped = gc.collect(
            [
                commit("Fix crash on login (#12)", sha="a" * 40),
                commit("fix crash on login (#99)", sha="b" * 40),
            ]
        )
        self.assertEqual(len(grouped["fixed"]), 1)
        self.assertIn("(#12)", grouped["fixed"][0]["desc"])

    def test_breaking_entries_go_to_breaking_section(self):
        grouped = gc.collect([commit("feat!: new cli")])
        self.assertIn("breaking", grouped)
        self.assertNotIn("feat", grouped)

    def test_keeps_only_non_empty_sections(self):
        self.assertEqual(gc.collect([commit("Merge branch 'main'")]), {})

    def test_deprecated_section_is_kept(self):
        grouped = gc.collect([commit("Deprecate v1 API")])
        self.assertIn("deprecated", grouped)

    def test_entries_carry_commit_metadata(self):
        entry = gc.collect([commit("fix: crash", sha="abcdef1234567890")])["fixed"][0]
        self.assertEqual(entry["commit"], "abcdef1")
        self.assertEqual(entry["author"], "Ada")


class RenderTest(unittest.TestCase):
    def test_markdown_links_commits(self):
        grouped = gc.collect([commit("feat(api): paginate", sha="abcdef1234567890")])
        out = gc.render_markdown(grouped, "1.2.0", "https://github.com/o/r", "2026-01-02")
        self.assertTrue(out.startswith("## [1.2.0] - 2026-01-02"))
        self.assertIn("### Added", out)
        self.assertIn(
            "**api:** paginate ([abcdef1](https://github.com/o/r/commit/abcdef1))", out
        )

    def test_markdown_without_repo_url(self):
        grouped = gc.collect([commit("fix: crash", sha="abcdef1234567890")])
        out = gc.render_markdown(grouped, "Unreleased", None, "2026-01-02")
        self.assertIn("- crash (abcdef1)", out)

    def test_markdown_renders_breaking_note(self):
        grouped = gc.collect(
            [commit("feat: auth", "BREAKING CHANGE: token format changed")]
        )
        out = gc.render_markdown(grouped, "2.0.0", None, "2026-01-02")
        self.assertIn("### Breaking Changes", out)
        self.assertIn("  - token format changed", out)

    def test_unreleased_is_never_dated(self):
        grouped = gc.collect([commit("fix: crash")])
        out = gc.render_markdown(grouped, "Unreleased", None, "2026-01-02")
        self.assertTrue(out.startswith("## [Unreleased]\n"))
        self.assertNotIn("2026-01-02", out)

    def test_repo_url_trailing_slash_is_stripped(self):
        grouped = gc.collect([commit("fix: crash", sha="abcdef1234567890")])
        out = gc.render_markdown(grouped, "1.0.0", "https://github.com/o/r/", "2026-01-02")
        self.assertNotIn("//commit/", out)
        self.assertIn("https://github.com/o/r/commit/abcdef1", out)

    def test_json_roundtrip(self):
        grouped = gc.collect([commit("fix: crash")])
        payload = json.loads(gc.render_json(grouped, "1.0.0", "2026-01-02"))
        self.assertEqual(payload["version"], "1.0.0")
        self.assertEqual(payload["sections"]["fixed"][0]["desc"], "crash")


class ChangelogDocumentTest(unittest.TestCase):
    BODY = "## [1.0.0] - 2026-01-05\n\n### Added\n- thing (abc1234)\n"
    OLD = "## [0.9.0] - 2026-01-01\n\n### Added\n- old (deadbee)\n"

    def test_new_document_gets_header_and_intro(self):
        doc = gc.build_changelog("", self.BODY, "1.0.0")
        self.assertTrue(doc.startswith("# Changelog\n\n" + gc.INTRO))
        self.assertEqual(doc.count("# Changelog"), 1)

    def test_repeat_insert_replaces_section(self):
        doc = gc.build_changelog("", self.BODY, "1.0.0")
        again = gc.build_changelog(doc, self.BODY, "1.0.0")
        self.assertEqual(doc, again)
        self.assertEqual(again.count("## [1.0.0]"), 1)

    def test_insert_after_intro_and_above_older_release(self):
        existing = f"# Changelog\n\n{gc.INTRO}\n\n{self.OLD}"
        doc = gc.build_changelog(existing, self.BODY, "1.0.0")
        self.assertEqual(doc.count("# Changelog"), 1)
        self.assertLess(doc.index(gc.INTRO), doc.index("## [1.0.0]"))
        self.assertLess(doc.index("## [1.0.0]"), doc.index("## [0.9.0]"))

    def test_existing_custom_h1_is_kept(self):
        existing = f"# Release notes\n\n{self.OLD}"
        doc = gc.build_changelog(existing, self.BODY, "1.0.0")
        self.assertEqual(doc.count("# Release notes"), 1)
        self.assertNotIn("# Changelog", doc)
        self.assertLess(doc.index("# Release notes"), doc.index("## [1.0.0]"))

    def test_fragment_gets_header_prepended(self):
        doc = gc.build_changelog(self.OLD, self.BODY, "1.0.0")
        self.assertEqual(doc.count("# Changelog"), 1)
        self.assertIn("## [0.9.0]", doc)
        self.assertLess(doc.index("## [1.0.0]"), doc.index("## [0.9.0]"))

    def test_unreleased_is_undated_and_merged(self):
        stored = gc.build_changelog(
            "", "## [Unreleased]\n\n### Added\n- old entry (aaa1111)\n", "Unreleased"
        )
        self.assertNotIn("Unreleased] -", stored)
        new = (
            "## [Unreleased]\n\n### Added\n- new entry (bbb2222)\n\n"
            "### Fixed\n- bug (ccc3333)\n"
        )
        merged = gc.build_changelog(stored, new, "Unreleased")
        self.assertEqual(merged.count("## [Unreleased]"), 1)
        self.assertIn("old entry", merged)
        self.assertIn("new entry", merged)
        self.assertIn("### Fixed", merged)

    def test_unreleased_merge_does_not_duplicate_entry(self):
        stored = gc.build_changelog(
            "", "## [Unreleased]\n\n### Added\n- same entry (aaa1111)\n", "Unreleased"
        )
        merged = gc.build_changelog(
            stored, "## [Unreleased]\n\n### Added\n- same entry (ddd4444)\n", "Unreleased"
        )
        self.assertEqual(merged.count("same entry"), 1)


class RangeTest(unittest.TestCase):
    def test_explicit_range_wins(self):
        self.assertEqual(
            gc.resolve_range("v1..HEAD", "2026-01-01"), ("v1..HEAD", "2026-01-01")
        )

    def test_since_used_when_no_range(self):
        self.assertEqual(gc.resolve_range(None, "2026-01-01"), (None, "2026-01-01"))

    def test_defaults_to_last_tag(self):
        with mock.patch.object(gc, "last_tag", return_value="v1.2.0"):
            self.assertEqual(gc.resolve_range(None, None), ("v1.2.0..HEAD", None))

    def test_until_alone_still_defaults_to_last_tag(self):
        with mock.patch.object(gc, "last_tag", return_value="v1.2.0"):
            self.assertEqual(gc.resolve_range(None, None), ("v1.2.0..HEAD", None))

    def test_no_tags_uses_full_history(self):
        with mock.patch.object(gc, "last_tag", return_value=None):
            self.assertEqual(gc.resolve_range(None, None), (None, None))

    @mock.patch("generate_changelog.subprocess.run")
    def test_last_tag_parses_describe(self, run):
        run.return_value = SimpleNamespace(returncode=0, stdout="v2.0.0\n", stderr="")
        self.assertEqual(gc.last_tag(), "v2.0.0")

    @mock.patch("generate_changelog.subprocess.run")
    def test_last_tag_none_when_repo_has_no_tags(self, run):
        run.return_value = SimpleNamespace(returncode=128, stdout="", stderr="fatal: no names")
        self.assertIsNone(gc.last_tag())


class ReadCommitsTest(unittest.TestCase):
    def _run(self, since, rev_ok=True, until=None):
        log = SimpleNamespace(
            returncode=0,
            stdout="abcd1234\x1fAda\x1f2026-01-02\x1ffix: crash\x1f\x1e",
            stderr="",
        )
        rev = SimpleNamespace(
            returncode=0 if rev_ok else 128, stdout="abcd1234\n" if rev_ok else "", stderr=""
        )
        with mock.patch("generate_changelog.subprocess.run") as run:
            run.side_effect = [rev, log]
            commits = gc.read_commits(None, since, until)
            self.assertEqual(len(commits), 1)
            log_cmd = run.call_args_list[1].args[0]
            return commits, log_cmd

    def test_tag_since_becomes_range(self):
        _, log_cmd = self._run("v1.2.0")
        self.assertIn("v1.2.0..HEAD", log_cmd)
        self.assertFalse(any(arg.startswith("--since") for arg in log_cmd))

    def test_date_since_stays_date_filter(self):
        _, log_cmd = self._run("2026-01-01", rev_ok=False)
        self.assertIn("--since=2026-01-01", log_cmd)

    def test_until_applies_alongside_a_range(self):
        with mock.patch("generate_changelog.subprocess.run") as run:
            run.return_value = SimpleNamespace(returncode=0, stdout="", stderr="")
            gc.read_commits("v1..HEAD", None, "2026-02-01")
            log_cmd = run.call_args.args[0]
        self.assertIn("v1..HEAD", log_cmd)
        self.assertIn("--until=2026-02-01", log_cmd)

    @mock.patch("generate_changelog.subprocess.run")
    def test_git_decodes_utf8(self, run):
        run.return_value = SimpleNamespace(returncode=0, stdout="ok", stderr="")
        self.assertEqual(gc.git("log"), "ok")
        kwargs = run.call_args.kwargs
        self.assertEqual(kwargs["encoding"], "utf-8")
        self.assertEqual(kwargs["errors"], "replace")


class ValidationTest(unittest.TestCase):
    def test_invalid_revision_is_rejected(self):
        with mock.patch("generate_changelog.is_rev", return_value=False):
            with self.assertRaises(gc.InvalidRevision):
                gc.validate_since("nosuchtag")

    def test_date_is_accepted(self):
        with mock.patch("generate_changelog.is_rev", return_value=False):
            gc.validate_since("2026-01-01")
            gc.validate_since("yesterday")
            gc.validate_since("2 weeks ago")

    def test_revision_is_accepted_for_since(self):
        with mock.patch("generate_changelog.is_rev", return_value=True):
            gc.validate_since("v1.2.0")

    def test_date_is_accepted_for_until(self):
        with mock.patch("generate_changelog.is_rev", return_value=False):
            gc.validate_until("2026-01-01")

    def test_until_must_be_a_date(self):
        with mock.patch("generate_changelog.is_rev", return_value=True):
            with self.assertRaises(gc.InvalidRevision):
                gc.validate_until("v1.2.0")
        with mock.patch("generate_changelog.is_rev", return_value=False):
            with self.assertRaises(gc.InvalidRevision):
                gc.validate_until("nope")


class MainTest(unittest.TestCase):
    def test_empty_range_writes_nothing_to_stdout(self):
        with mock.patch.object(gc, "read_commits", return_value=[]):
            code, out, err = run_main("v1.0.0..v1.0.0", "--version", "9.0.0")
        self.assertEqual(code, 0)
        self.assertEqual(out, "")
        self.assertIn("nothing written", err)

    def test_empty_range_does_not_create_output_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "out.md"
            with mock.patch.object(gc, "read_commits", return_value=[]):
                code, _, _ = run_main("--all", "-o", str(target), "--version", "9.0.0")
            self.assertEqual(code, 0)
            self.assertFalse(target.exists())

    def test_json_with_update_exits_1(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "CHANGELOG.md"
            code, out, err = run_main(
                "--format", "json", "--update", str(target), "--version", "1.0.0"
            )
            self.assertEqual(code, 1)
            self.assertEqual(out, "")
            self.assertIn("only supports markdown", err)
            self.assertFalse(target.exists())


@unittest.skipUnless(GIT, "git is not installed")
class RealRepoTest(unittest.TestCase):
    """End-to-end tests against real repositories and real `git log` output."""

    def setUp(self):
        self.repo = self._make_repo()
        self._cwd = os.getcwd()
        os.chdir(self.repo)

    def tearDown(self):
        os.chdir(self._cwd)
        force_rmtree(self.repo)

    @staticmethod
    def _make_repo():
        # Normally a real temp dir; some locked-down Windows hosts refuse git
        # writes outside the project tree, so fall back to a dir next to tests.
        for parent in (None, str(ROOT)):
            path = Path(tempfile.mkdtemp(prefix="changelog-test-", dir=parent))
            proc = subprocess.run(
                [GIT, "init", "-q"], cwd=str(path), capture_output=True, text=True
            )
            if proc.returncode == 0:
                return path
            force_rmtree(path)
        raise unittest.SkipTest("git cannot create a repository in this environment")

    def git(self, *args, date=None):
        env = os.environ.copy()
        env.setdefault("GIT_AUTHOR_NAME", "Ada")
        env.setdefault("GIT_AUTHOR_EMAIL", "ada@example.com")
        env.setdefault("GIT_COMMITTER_NAME", "Ada")
        env.setdefault("GIT_COMMITTER_EMAIL", "ada@example.com")
        if date:
            env["GIT_AUTHOR_DATE"] = env["GIT_COMMITTER_DATE"] = date
        proc = subprocess.run(
            [GIT, *args],
            cwd=str(self.repo),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
        )
        if proc.returncode != 0:
            self.fail(f"git {' '.join(args)} failed: {proc.stderr}")
        return proc

    def commit(self, message, date="2026-01-01T12:00:00+00:00"):
        self.git("-c", "commit.gpgsign=false", "commit", "-q", "--allow-empty",
                 "-m", message, date=date)

    def tag(self, name):
        self.git("tag", name)

    def test_non_conventional_commits_are_categorised(self):
        for message in ("Fix crash on login", "Add retry", "Remove old flag", "Bump deps"):
            self.commit(message)
        code, out, err = run_main("--all", "--version", "1.0.0", "--today", "2026-01-05")
        self.assertEqual(code, 0, err)
        self.assertIn("### Added\n- Add retry", out)
        self.assertIn("### Changed\n- Bump deps", out)
        self.assertIn("### Removed\n- Remove old flag", out)
        self.assertIn("### Fixed\n- Fix crash on login", out)
        self.assertNotIn("### Other", out)

    def test_merge_subjects_are_skipped_and_duplicates_collapse(self):
        self.commit("Fix crash on login (#12)")
        self.commit("Merge stable into main")
        self.commit("Fix crash on login (#99)")
        code, out, err = run_main("--all", "--version", "1.0.0")
        self.assertEqual(code, 0, err)
        self.assertNotIn("Merge", out)
        self.assertEqual(out.count("Fix crash on login"), 1)
        self.assertEqual(out.count("## [1.0.0]"), 1)

    def test_empty_range_writes_nothing_and_does_not_touch_files(self):
        self.commit("First")
        self.tag("v2.0.0")
        target = self.repo / "out.md"
        code, out, err = run_main(
            "--since", "v2.0.0", "--version", "9.0.0", "-o", str(target)
        )
        self.assertEqual(code, 0)
        self.assertEqual(out, "")
        self.assertFalse(target.exists())
        self.assertIn("nothing written", err)

        changelog = self.repo / "CHANGELOG.md"
        changelog.write_text("# Changelog\n\nkeep me\n", encoding="utf-8")
        code, out, _ = run_main(
            "--since", "v2.0.0", "--version", "9.0.0", "--update", str(changelog)
        )
        self.assertEqual(code, 0)
        self.assertEqual(changelog.read_text(encoding="utf-8"), "# Changelog\n\nkeep me\n")

    def test_since_tag_limits_the_range(self):
        self.commit("Base")
        self.tag("v1.0.0")
        self.commit("Add later")
        code, out, err = run_main("--since", "v1.0.0", "--version", "1.1.0")
        self.assertEqual(code, 0, err)
        self.assertIn("Add later", out)
        self.assertNotIn("Base", out)

    def test_until_alone_uses_last_tag_and_date(self):
        self.commit("Base", date="2026-01-01T12:00:00+00:00")
        self.tag("v1.0.0")
        self.commit("Add middle", date="2026-02-01T12:00:00+00:00")
        self.commit("Add late", date="2026-03-01T12:00:00+00:00")
        code, out, err = run_main("--until", "2026-02-15", "--version", "1.1.0")
        self.assertEqual(code, 0, err)
        self.assertIn("Add middle", out)
        self.assertNotIn("Add late", out)
        self.assertNotIn("Base", out)

        code, out, err = run_main(
            "--since", "2026-01-15", "--until", "2026-02-15", "--version", "1.1.0"
        )
        self.assertEqual(code, 0, err)
        self.assertIn("Add middle", out)
        self.assertNotIn("Add late", out)

    def test_invalid_since_revision_errors(self):
        self.commit("First")
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            with self.assertRaises(SystemExit) as ctx:
                gc.main(["--since", "nosuchtag"])
        self.assertEqual(ctx.exception.code, 2)
        self.assertIn("neither a valid revision nor a date", err.getvalue())

    def test_since_and_positional_range_are_rejected(self):
        self.commit("First")
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            with self.assertRaises(SystemExit) as ctx:
                gc.main(["--since", "v1.0.0", "v1.0.0..HEAD"])
        self.assertEqual(ctx.exception.code, 2)
        self.assertIn("cannot be combined", err.getvalue())

    def test_update_is_idempotent_and_inserts_after_intro(self):
        self.commit("Base")
        self.tag("v1.0.0")
        self.commit("Add retry")
        target = self.repo / "CHANGELOG.md"
        argv = (
            "--update", str(target), "--version", "1.1.0",
            "--repo-url", "https://github.com/o/r/", "--today", "2026-01-05",
        )
        first_code, _, _ = run_main(*argv)
        self.assertEqual(first_code, 0)
        first = target.read_text(encoding="utf-8")
        second_code, _, _ = run_main(*argv)
        self.assertEqual(second_code, 0)
        second = target.read_text(encoding="utf-8")
        self.assertEqual(first, second)
        self.assertEqual(second.count("## [1.1.0]"), 1)
        self.assertEqual(second.count("# Changelog"), 1)
        self.assertLess(second.index(gc.INTRO), second.index("## [1.1.0]"))
        self.assertNotIn("//commit/", second)

        self.commit("Add another retry")
        run_main(*argv)
        third = target.read_text(encoding="utf-8")
        self.assertEqual(third.count("## [1.1.0]"), 1)
        self.assertIn("Add another retry", third)

    def test_update_keeps_newer_section_above_older(self):
        self.commit("Base")
        self.tag("v1.0.0")
        self.commit("Add first")
        target = self.repo / "CHANGELOG.md"
        run_main("--update", str(target), "--version", "1.1.0", "--today", "2026-01-05")
        self.commit("Add second")
        run_main("--update", str(target), "--version", "1.2.0", "--today", "2026-01-06")
        text = target.read_text(encoding="utf-8")
        self.assertEqual(text.count("## [1.1.0]"), 1)
        self.assertEqual(text.count("## [1.2.0]"), 1)
        self.assertLess(text.index("## [1.2.0]"), text.index("## [1.1.0]"))

    def test_output_file_gets_full_header_and_keeps_one_h1(self):
        self.commit("Base")
        target = self.repo / "out.md"
        code, _, err = run_main(
            "--all", "--version", "1.0.0", "-o", str(target), "--today", "2026-01-05"
        )
        self.assertEqual(code, 0, err)
        text = target.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("# Changelog\n\n" + gc.INTRO))
        self.assertEqual(text.count("# Changelog"), 1)
        self.assertIn("## [1.0.0] - 2026-01-05", text)

        code, _, _ = run_main(
            "--all", "--version", "1.1.0", "-o", str(target), "--today", "2026-01-06"
        )
        self.assertEqual(code, 0)
        text = target.read_text(encoding="utf-8")
        self.assertEqual(text.count("# Changelog"), 1)
        self.assertEqual(text.count("## [1.0.0]"), 1)
        self.assertEqual(text.count("## [1.1.0]"), 1)

    def test_output_is_lf_only(self):
        self.commit("Fix crash")
        target = self.repo / "out.md"
        run_main("--all", "--version", "1.0.0", "-o", str(target))
        self.assertNotIn(b"\r\n", target.read_bytes())

        target.write_bytes(
            b"# Changelog\r\n\r\n## [0.9.0] - 2026-01-01\r\n\r\n### Added\r\n- old\r\n"
        )
        run_main("--all", "--version", "1.0.0", "--update", str(target))
        self.assertNotIn(b"\r\n", target.read_bytes())
        self.assertIn("old", target.read_text(encoding="utf-8"))

    def test_json_output_file(self):
        self.commit("Fix crash")
        target = self.repo / "out.json"
        code, _, _ = run_main("--all", "--version", "1.0.0", "--format", "json",
                              "-o", str(target))
        self.assertEqual(code, 0)
        payload = json.loads(target.read_text(encoding="utf-8"))
        self.assertEqual(payload["version"], "1.0.0")
        self.assertEqual(payload["sections"]["fixed"][0]["desc"], "Fix crash")


class ShellEntryPointTest(unittest.TestCase):
    def test_bash_help(self):
        bash = shutil.which("bash")
        if not bash:
            self.skipTest("bash is not installed on this Windows host")
        proc = subprocess.run(
            [bash, str(ROOT / "changelog.sh"), "--help"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("--since", proc.stdout)


if __name__ == "__main__":
    unittest.main()
