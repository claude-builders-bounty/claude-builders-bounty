#!/usr/bin/env python3
"""Tests for claude-review: PR reference parsing, diff splitting and prompt
budgets, strict structured-output validation, rendering, retry, posting
idempotency, and CLI exit codes. Standard library only, no network.

Run from anywhere:
  python claude-review/tests/test_claude_review.py
  python -m unittest discover -s claude-review/tests
"""
import importlib.machinery
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock
import urllib.error

sys.dont_write_bytecode = True

TOOL_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                         "claude-review")


def load_tool():
    loader = importlib.machinery.SourceFileLoader("claude_review", TOOL_PATH)
    spec = importlib.util.spec_from_loader("claude_review", loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


mod = load_tool()

# Real `git diff` output: git does NOT quote paths with spaces, it quotes
# non-ASCII paths, and it prints "Binary files ... differ" for binaries.
REAL_GIT_DIFF = ("diff --git \"a/caf\\303\\251.py\" \"b/caf\\303\\251.py\"\nindex 7898192..6178079 100644\n--- \"a/caf\\303\\251.py\"\n+++ \"b/caf\\303\\251.py\"\n@@ -1 +1 @@\n-a\n+b\ndiff --git a/foo bar.py b/foo bar.py\nindex a29bdeb..7686dc4 100644\n--- a/foo bar.py\t\n+++ b/foo bar.py\t\n@@ -1 +1 @@\n-line1\n+line1 changed\ndiff --git a/logo.bin b/logo.bin\nindex bfa7018..ffd1eec 100644\nBinary files a/logo.bin and b/logo.bin differ\n")
WORKFLOW_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))), ".github", "workflows", "claude-review.yml")
README_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(
    __file__))), "README.md")


VALID_REVIEW = {
    "summary": ["Adds popitem() to the cookie jar.", "Restores dict-like behavior."],
    "risks": ["Order differs from dict.popitem()."],
    "suggestions": ["Document the per-cookie removal."],
    "confidence": "High",
}


class FakeResponse(object):
    def __init__(self, data):
        self._data = data

    def read(self):
        return self._data

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def http_error(code, body=b"denied"):
    return urllib.error.HTTPError(
        "https://api.github.com/x", code, "err", {}, io.BytesIO(body))


# --- PR reference parsing --------------------------------------------------

class TestParsePRReference(unittest.TestCase):
    def test_accepted(self):
        cases = [
            ("https://github.com/owner/repo/pull/123", ("owner", "repo", 123)),
            ("https://github.com/owner/repo/pull/123?files=1#issuecomment",
             ("owner", "repo", 123)),
            ("github.com/owner/repo/pull/123", ("owner", "repo", 123)),
            ("owner/repo#123", ("owner", "repo", 123)),
            ("owner/repo/pull/42", ("owner", "repo", 42)),
            ("owner/repo/pull/42/", ("owner", "repo", 42)),
            ("7", ("owner", "repo", 7)),
        ]
        for value, expected in cases:
            repo = "owner/repo" if value == "7" else None
            self.assertEqual(mod.parse_pr_reference(value, repo), expected, value)

    def test_rejected(self):
        bad = [
            "https://notgithub.com/owner/repo/pull/123",
            "https://github.com.evil.com/owner/repo/pull/123",
            "https://github-us-east-1.foo.com/owner/repo/pull/123",
            "https://github.com/owner/repo/pull/123abc",
            "https://github.com/owner/repo/pull/0",
            "https://github.com/owner/repo/blob/main/x.py",
            "https://github.com/owner",
            "hello world",
            "-1",
            "0",
        ]
        for value in bad:
            with self.assertRaises(ValueError, msg=value):
                mod.parse_pr_reference(value)

    def test_repo_validation(self):
        for repo in ("owner", "owner/repo/extra", "/owner/repo/", "owner/", "/repo"):
            with self.assertRaises(ValueError, msg=repo):
                mod.parse_pr_reference("7", repo=repo)
        with self.assertRaises(ValueError):
            mod.parse_pr_reference("7")

    def test_positive_int_type(self):
        import argparse as argparse_module
        self.assertEqual(mod.positive_int("5"), 5)
        for bad in ("0", "-1", "abc", "1.5"):
            with self.assertRaises(argparse_module.ArgumentTypeError, msg=bad):
                mod.positive_int(bad)


# --- diff splitting ---------------------------------------------------------

class TestSplitDiff(unittest.TestCase):
    def test_plain_path(self):
        diff = ("diff --git a/x.py b/x.py\n--- a/x.py\n+++ b/x.py\n"
                "@@ -1 +1 @@\n-a\n+b\n")
        self.assertEqual(list(mod.split_diff_by_file(diff)), ["x.py"])

    def test_git_quoted_path(self):
        line = 'diff --git "a/caf\\303\\251.py" "b/caf\\303\\251.py"'
        diff = line + "\n--- a/x\n+++ b/x\n@@ -1 +1 @@\n-a\n+b\n"
        self.assertEqual(list(mod.split_diff_by_file(diff)), ["caf\u00e9.py"])

    def test_unparseable_header_falls_back(self):
        diff = "diff --git something weird here\ncontent\n"
        self.assertEqual(list(mod.split_diff_by_file(diff)), ["unknown"])


SYNTHETIC_DIFF = "".join(
    "diff --git a/file%d.py b/file%d.py\nindex 1..2 100644\n"
    "--- a/file%d.py\n+++ b/file%d.py\n@@ -1,3 +1,%d @@\n" % (i, i, i, i, size)
    + "".join("+line %d of file %d\n" % (j, i) for j in range(size))
    for i, size in ((1, 500), (2, 5000), (3, 9000), (4, 200)))

SYNTHETIC_FILES = [
    {"filename": "file%d.py" % i, "status": "modified",
     "additions": s, "deletions": 0, "changes": s}
    for i, s in ((1, 500), (2, 5000), (3, 9000), (4, 200))]

SYNTHETIC_META = {
    "number": 1, "title": "synthetic", "state": "open",
    "user": {"login": "tester"}, "additions": 14700, "deletions": 0,
    "changed_files": 4, "body": "test body",
    "head": {"ref": "feature"}, "base": {"ref": "main", "repo": {"full_name": "owner/repo"}},
}


# --- prompt building --------------------------------------------------------

class TestBuildPrompt(unittest.TestCase):
    def test_priority_and_truncation(self):
        prompt, included, total = mod.build_prompt(
            SYNTHETIC_META, SYNTHETIC_FILES, SYNTHETIC_DIFF,
            total_budget=6000, per_file_budget=2000)
        self.assertEqual((included, total), (3, 4))
        self.assertLess(prompt.index("file3.py\n@@"), prompt.index("file2.py\n@@"))
        self.assertLess(prompt.index("file1.py\n@@"), prompt.index("# Files not included"))
        self.assertIn("- file4.py (modified, +200/-0) - omitted", prompt)
        self.assertIn("[this file's diff truncated at 2000 characters]", prompt)
        self.assertIn("omitted: global size budget exhausted", prompt)
        self.assertIn("Diff sections included: 3 of 4 changed files.", prompt)

    def test_data_isolated_from_instructions(self):
        prompt, _, _ = mod.build_prompt(
            SYNTHETIC_META, SYNTHETIC_FILES, SYNTHETIC_DIFF, 6000, 2000)
        head = prompt[:prompt.index(mod.DATA_BEGIN)]
        self.assertIn("untrusted", head)
        self.assertLess(head.index("Respond with ONLY a single JSON object"),
                        prompt.index(mod.DATA_BEGIN))
        self.assertGreater(prompt.index(mod.DATA_END), prompt.index("# Diff"))
        self.assertLess(head.index(mod.REVIEW_INSTRUCTIONS[:40]),
                        prompt.index("BEGIN PULL REQUEST DATA"))

    def test_inventory_capped(self):
        files = [{"filename": "file%04d.py" % i, "status": "modified",
                  "additions": 1, "deletions": 0, "changes": 1}
                 for i in range(300)]
        diff = "".join(
            "diff --git a/file%04d.py b/file%04d.py\n--- a/file%04d.py\n"
            "+++ b/file%04d.py\n@@ -0,0 +1 @@\n+x\n" % (i, i, i, i)
            for i in range(300))
        prompt, _, _ = mod.build_prompt(
            SYNTHETIC_META, files, diff, total_budget=10 ** 7, per_file_budget=1000)
        listed = [line for line in prompt.split("\n")
                  if line.startswith("- file") and "(modified" in line
                  and "omitted" not in line]
        self.assertLessEqual(len(listed), mod.MAX_LISTED_NAMES)
        self.assertIn("and 150 more file(s), not listed", prompt)

    def test_long_filename_capped(self):
        long_name = "d/" + ("x" * 500) + ".py"
        files = [{"filename": long_name, "status": "modified",
                  "additions": 1, "deletions": 0, "changes": 1}]
        diff = ("diff --git a/%s b/%s\n--- a/%s\n+++ b/%s\n@@ -0,0 +1 @@\n+x\n"
                % (long_name, long_name, long_name, long_name))
        prompt, _, _ = mod.build_prompt(
            SYNTHETIC_META, files, diff, total_budget=2000, per_file_budget=300)
        self.assertIn("+305 chars]", prompt)
        listing = prompt.split("# Changed files")[1].split("# Diff")[0]
        self.assertLess(len(listing), 1000)

    def test_binary_only_pr_has_no_patch(self):
        files = [{"filename": "logo.png", "status": "added",
                  "additions": 0, "deletions": 0, "changes": 0}]
        prompt, included, total = mod.build_prompt(
            SYNTHETIC_META, files, "no textual diff here\n", 150000, 8000)
        self.assertEqual((included, total), (0, 1))
        self.assertIn("binary file (the API provides no patch for it)", prompt)


# --- structured validation --------------------------------------------------

class TestStructuredValidation(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(mod.validate_structured(VALID_REVIEW), [])

    def test_summary_sentence_count(self):
        for sentences in ([], ["One sentence."],
                          ["A.", "B.", "C.", "D."]):
            review = dict(VALID_REVIEW, summary=sentences)
            self.assertTrue(mod.validate_structured(review), sentences)

    def test_summary_sentence_shape(self):
        cases = [["No period at all", "Second one."],
                 ["", "Second one."],
                 ["First.\nSecond.", "One more."],
                 ["Not a string", "One more."],
                 ["Try e.g. something here.", "One more."],
                 ["First part. Second part in one string.", "One more."],
                 ["One! Two!", "Three? Four."],
                 ["Well done! Really?", "One more."]]
        for summary in cases:
            review = dict(VALID_REVIEW, summary=summary)
            self.assertTrue(mod.validate_structured(review), summary)

    def test_lists_required(self):
        for key in ("risks", "suggestions"):
            for bad in ([], "None identified.", None):
                review = dict(VALID_REVIEW)
                review[key] = bad
                self.assertTrue(mod.validate_structured(review), (key, bad))
        review = dict(VALID_REVIEW, risks=["line1\nline2"])
        self.assertTrue(mod.validate_structured(review))

    def test_confidence_enum(self):
        for bad in ("Mediumish", "high-ish", "", None, 5):
            review = dict(VALID_REVIEW, confidence=bad)
            self.assertTrue(mod.validate_structured(review), bad)
        self.assertEqual(mod.validate_structured(
            dict(VALID_REVIEW, confidence="medium")), [])
        self.assertEqual(
            mod.normalize_structured(dict(VALID_REVIEW, confidence="medium"))["confidence"],
            "Medium")

    def test_extract_json_accepts_only_bare_object(self):
        self.assertEqual(mod.extract_json_object('{"a": 1}'), {"a": 1})
        self.assertEqual(mod.extract_json_object('  {"a": 1}\n'), {"a": 1})

    def test_extract_json_rejects_every_sloppy_form(self):
        bad = [
            "", "no json at all", "## Summary of changes\ntext",
            "[1, 2, 3]",
            '[{"summary": ["One."]}]',
            '```json\n{"a": 1}\n```',
            '```\n{"a": 1}\n```',
            'Sure!\n{"a": {"b": 2}}\nDone.',
            '{"a": 1}\n{"b": 2}',
            '{"a": 1} {"b": 2}',
            '{"a": 1, "a": 2}',
            '{"summary": ["One."], "summary": ["Two."]}',
            '{"a": 1,}',
            mod.REVIEW_INSTRUCTIONS,
            mod.DATA_BEGIN + " data " + mod.DATA_END,
        ]
        for value in bad:
            with self.assertRaises(mod.ValidationError, msg=value[:40]):
                mod.extract_json_object(value)

    def test_parse_model_output(self):
        review = mod.parse_model_output(json.dumps(VALID_REVIEW))
        self.assertEqual(review["summary"], VALID_REVIEW["summary"])
        with self.assertRaises(mod.ValidationError):
            mod.parse_model_output(json.dumps(dict(VALID_REVIEW, confidence="Mediumish")))

    def test_summary_accepts_bang_and_question_endings(self):
        review = dict(VALID_REVIEW, summary=["Fixed it!", "Coverage good?"])
        self.assertEqual(mod.validate_structured(review), [])

    def test_rejects_markdown_structure_injection(self):
        cases = [
            dict(VALID_REVIEW, summary=["~~~Changes apply.", "Tests pass."]),
            dict(VALID_REVIEW, summary=["```Changes apply.", "Tests pass."]),
            dict(VALID_REVIEW, risks=["Risk.\r\r## Other heading"]),
            dict(VALID_REVIEW, summary=["Adds feature.\u200b", "Second one."]),
            dict(VALID_REVIEW, risks=["Risk with \ud800 surrogate"]),
            dict(VALID_REVIEW, summary=["# Heading look.", "Second one."]),
        ]
        for review in cases:
            self.assertTrue(mod.validate_structured(review), review)

    def test_rejects_packed_punctuation_and_punctuation_only(self):
        for summary in (["One!Two!", "Three?Four."],
                        [".", "?"],
                        ["No!", "?Also here."]):
            review = dict(VALID_REVIEW, summary=summary)
            self.assertTrue(mod.validate_structured(review), summary)

    def test_rejects_extra_keys_and_nan(self):
        review = dict(VALID_REVIEW)
        review["Summary"] = ["Ignored."]
        self.assertTrue(mod.validate_structured(review))
        for payload in (
                '{"summary": ["One."], "risks": ["Two."], '
                '"suggestions": ["Three."], "confidence": "High", '
                '"extra": NaN}',
                '{"summary": ["One."], "risks": ["Two."], '
                '"suggestions": ["Three."], "confidence": NaN}'):
            with self.assertRaises(mod.ValidationError):
                mod.extract_json_object(payload)

    def test_deep_nesting_is_a_validation_error_not_a_crash(self):
        deep = "[" * 5000 + "]" * 5000
        with self.assertRaises(mod.ValidationError):
            mod.extract_json_object(deep)

    def test_surrogate_never_reaches_the_output_file(self):
        payload = json.dumps(dict(VALID_REVIEW, risks=["Risk \ud800 here"]))
        with self.assertRaises(mod.ValidationError):
            mod.parse_model_output(payload)

    def test_render_markdown(self):
        rendered = mod.render_markdown(VALID_REVIEW)
        lines = rendered.split("\n")
        self.assertEqual(lines[0], "## Summary of changes")
        self.assertEqual(lines[1], " ".join(VALID_REVIEW["summary"]))
        self.assertEqual(lines[3], "## Identified risks")
        self.assertEqual(lines[4], "- " + VALID_REVIEW["risks"][0])
        self.assertEqual(lines[6], "## Improvement suggestions")
        self.assertEqual(lines[7], "- " + VALID_REVIEW["suggestions"][0])
        self.assertEqual(lines[9], "**Confidence score:** High")


# --- retry -------------------------------------------------------------------

class TestGenerateReview(unittest.TestCase):
    def test_retry_then_success(self):
        bad = json.dumps(dict(VALID_REVIEW, confidence="Mediumish"))
        good = json.dumps(VALID_REVIEW)
        with mock.patch.object(mod, "run_anthropic_api",
                               side_effect=[bad, good]) as fake:
            review = mod.generate_review("prompt", "api", None, 10)
        self.assertEqual(review["confidence"], "High")
        self.assertEqual(fake.call_count, 2)
        self.assertIn("IMPORTANT", fake.call_args_list[1][0][0])

    def test_two_failures_raise(self):
        bad = "not json"
        with mock.patch.object(mod, "run_anthropic_api",
                               side_effect=[bad, bad]) as fake:
            with self.assertRaises(mod.ValidationError):
                mod.generate_review("prompt", "api", None, 10)
        self.assertEqual(fake.call_count, 2)

    def test_backend_error_propagates(self):
        with mock.patch.object(mod, "run_claude_cli",
                               side_effect=mod.BackendError("boom")) as fake:
            with self.assertRaises(mod.BackendError):
                mod.generate_review("prompt", "claude", None, 10)
        self.assertEqual(fake.call_count, 1)


# --- GitHub API layer --------------------------------------------------------

class TestApiLayer(unittest.TestCase):
    def test_timeout_becomes_fetch_error(self):
        with mock.patch.object(mod, "github_token", return_value=None), \
             mock.patch("time.sleep"), \
             mock.patch.object(mod.urllib.request, "urlopen",
                               side_effect=TimeoutError("read timed out")):
            with self.assertRaises(mod.FetchError):
                mod.api_get_json("https://api.github.com/x")

    def test_invalid_json_becomes_fetch_error(self):
        with mock.patch.object(mod, "github_token", return_value=None), \
             mock.patch.object(mod.urllib.request, "urlopen",
                               return_value=FakeResponse(b"<html>not json</html>")):
            with self.assertRaises(mod.FetchError):
                mod.api_get_json("https://api.github.com/x")

    def test_http_429_retried(self):
        with mock.patch.object(mod, "github_token", return_value=None), \
             mock.patch("time.sleep"), \
             mock.patch.object(mod.urllib.request, "urlopen",
                               side_effect=[http_error(429),
                                            FakeResponse(b'{"ok": true}')]) as fake:
            result = mod.api_get_json("https://api.github.com/x")
        self.assertEqual(result, {"ok": True})
        self.assertEqual(fake.call_count, 2)

    def test_http_403_raises_without_retry(self):
        with mock.patch.object(mod, "github_token", return_value=None), \
             mock.patch("time.sleep"), \
             mock.patch.object(mod.urllib.request, "urlopen",
                               side_effect=http_error(403)) as fake:
            with self.assertRaises(mod.FetchError):
                mod.api_get_json("https://api.github.com/x")
        self.assertEqual(fake.call_count, 1)


# --- posting idempotency -----------------------------------------------------

class TestPosting(unittest.TestCase):
    def test_posts_when_no_previous_comment(self):
        with mock.patch.object(mod, "api_get_json",
                               side_effect=[{"login": "bot"},
                                            [{"id": 1, "body": "unrelated"}]]), \
             mock.patch.object(mod, "api_post_json",
                               return_value={"html_url": "u"}) as post, \
             mock.patch.object(mod, "api_patch_json") as patch:
            url, created = mod.post_review_comment("o", "r", 1, "body")
        self.assertTrue(created)
        self.assertEqual(url, "u")
        sent = post.call_args[0][1]["body"]
        self.assertTrue(sent.startswith(mod.COMMENT_MARKER))
        patch.assert_not_called()

    def test_updates_existing_comment(self):
        comments = [{"id": 42, "body": "hi\n" + mod.COMMENT_MARKER,
                     "user": {"login": "bot"}}]
        with mock.patch.object(mod, "api_get_json",
                               side_effect=[{"login": "bot"}, comments]), \
             mock.patch.object(mod, "api_post_json") as post, \
             mock.patch.object(mod, "api_patch_json",
                               return_value={"html_url": "u2"}) as patch:
            url, created = mod.post_review_comment("o", "r", 1, "body")
        self.assertFalse(created)
        self.assertEqual(url, "u2")
        post.assert_not_called()
        self.assertIn("/issues/comments/42", patch.call_args[0][0])
        self.assertIn(mod.COMMENT_MARKER, patch.call_args[0][1]["body"])

    def test_never_patches_foreign_authors_comment(self):
        comments = [{"id": 41, "body": "hi " + mod.COMMENT_MARKER,
                     "user": {"login": "someone-else"}}]
        with mock.patch.object(mod, "api_get_json",
                               side_effect=[{"login": "bot"}, comments]), \
             mock.patch.object(mod, "api_post_json",
                               return_value={"html_url": "u"}) as post, \
             mock.patch.object(mod, "api_patch_json") as patch:
            url, created = mod.post_review_comment("o", "r", 1, "body")
        self.assertTrue(created)
        post.assert_called_once()
        patch.assert_not_called()

    def test_installation_token_falls_back_to_actions_bot(self):
        comments = [
            {"id": 41, "body": mod.COMMENT_MARKER + " older",
             "user": {"login": "someone-else"}},
            {"id": 42, "body": "x " + mod.COMMENT_MARKER,
             "user": {"login": "github-actions[bot]"}},
        ]
        err = mod.FetchError("GitHub API HTTP 403 for "
                             "https://api.github.com/user: "
                             "Resource not accessible by integration")
        with mock.patch.object(mod, "api_get_json",
                               side_effect=[err, comments]), \
             mock.patch.object(mod.sys, "stderr", io.StringIO()), \
             mock.patch.object(mod, "api_post_json") as post, \
             mock.patch.object(mod, "api_patch_json",
                               return_value={"html_url": "u2"}) as patch:
            url, created = mod.post_review_comment("o", "r", 1, "body")
        self.assertFalse(created)
        self.assertIn("/issues/comments/42", patch.call_args[0][0])
        post.assert_not_called()

    def test_user_lookup_error_other_than_403_raises(self):
        err = mod.FetchError("GitHub API HTTP 401 for "
                             "https://api.github.com/user: Bad credentials")
        with mock.patch.object(mod, "api_get_json", side_effect=[err]):
            with self.assertRaises(mod.FetchError):
                mod.find_existing_review_comment("o", "r", 1)

    def test_updates_own_comment_not_a_foreign_one(self):
        comments = [
            {"id": 41, "body": mod.COMMENT_MARKER + " older",
             "user": {"login": "someone-else"}},
            {"id": 42, "body": "x " + mod.COMMENT_MARKER,
             "user": {"login": "bot"}},
        ]
        with mock.patch.object(mod, "api_get_json",
                               side_effect=[{"login": "bot"}, comments]), \
             mock.patch.object(mod, "api_post_json") as post, \
             mock.patch.object(mod, "api_patch_json",
                               return_value={"html_url": "u2"}) as patch:
            url, created = mod.post_review_comment("o", "r", 1, "body")
        self.assertFalse(created)
        self.assertIn("/issues/comments/42", patch.call_args[0][0])
        post.assert_not_called()


# --- CLI end-to-end (mocked network) ------------------------------------------

class TestMain(unittest.TestCase):
    def run_main(self, argv, fetch=None, **patches):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(mod.sys, "stdout", out), \
             mock.patch.object(mod.sys, "stderr", err):
            with mock.patch.object(mod, "fetch_pull_request",
                                   side_effect=fetch or (lambda *a: (_ for _ in ()).throw(
                                       AssertionError("fetch should not be called")))):
                for name, value in patches.items():
                    patcher = mock.patch.object(mod, name, value)
                    patcher.start()
                    self.addCleanup(patcher.stop)
                code = mod.main(argv)
        return code, out.getvalue(), err.getvalue()

    def synthetic_fetch(self, *args):
        return SYNTHETIC_META, SYNTHETIC_FILES, SYNTHETIC_DIFF

    def test_usage_errors_exit_2(self):
        for argv in (["--pr", "0", "--repo", "owner/repo"],
                     ["--pr", "notgithub.com/o/r/pull/1"],
                     ["--pr", "1", "--repo", "owner"],
                     ["--pr", "https://github.com/o/r/pull/1", "--per-file-chars", "-1"],
                     ["--pr", "https://github.com/o/r/pull/1", "--max-chars", "0"]):
            with self.assertRaises(SystemExit) as ctx:
                mod.main(argv)
            self.assertEqual(ctx.exception.code, 2, argv)

    def test_empty_pr_exits_0_without_llm(self):
        empty = ({"number": 1, "changed_files": 0, "additions": 0, "deletions": 0},
                 [], "")
        code, out, err = self.run_main(["--pr", "https://github.com/o/r/pull/1"],
                                       fetch=lambda *a: empty)
        self.assertEqual(code, 0)
        self.assertIn("nothing to review", err)

    def test_binary_only_pr_exits_0_without_llm(self):
        files = [{"filename": "logo.png", "status": "added",
                  "additions": 0, "deletions": 0, "changes": 0}]
        code, out, err = self.run_main(
            ["--pr", "https://github.com/o/r/pull/1"],
            fetch=lambda *a: (SYNTHETIC_META, files, "no textual diff\n"))
        self.assertEqual(code, 0)
        self.assertIn("binary-only change", err)

    def test_fetch_error_exits_3(self):
        def boom(*args):
            raise mod.FetchError("404")
        code, _, err = self.run_main(["--pr", "https://github.com/o/r/pull/1"],
                                     fetch=boom)
        self.assertEqual(code, 3)

    def test_no_backend_exits_4(self):
        code, _, err = self.run_main(
            ["--pr", "https://github.com/o/r/pull/1"],
            fetch=self.synthetic_fetch,
            resolve_backend=mock.Mock(return_value=None))
        self.assertEqual(code, 4)

    def test_dry_run_prints_prompt(self):
        code, out, err = self.run_main(
            ["--pr", "https://github.com/o/r/pull/1", "--dry-run"],
            fetch=self.synthetic_fetch)
        self.assertEqual(code, 0)
        self.assertIn(mod.DATA_BEGIN, out)
        self.assertIn("Diff sections included:", out)

    def test_success_renders_and_posts(self):
        fake_generate = mock.Mock(
            return_value=mod.normalize_structured(VALID_REVIEW))
        fake_post = mock.Mock(return_value=("https://example/comment", True))
        with tempfile.TemporaryDirectory() as tmp:
            target = os.path.join(tmp, "review.md")
            code, out, err = self.run_main(
                ["--pr", "https://github.com/o/r/pull/1", "--post",
                 "--output", target],
                fetch=self.synthetic_fetch,
                resolve_backend=mock.Mock(return_value="claude"),
                generate_review=fake_generate,
                post_review_comment=fake_post)
            self.assertEqual(code, 0)
            self.assertIn("## Summary of changes", out)
            self.assertIn("**Confidence score:** High", out)
            self.assertIn("posted", err)
            with open(target, encoding="utf-8") as handle:
                self.assertIn("## Identified risks", handle.read())

    def test_validation_failure_exits_5(self):
        code, _, err = self.run_main(
            ["--pr", "https://github.com/o/r/pull/1"],
            fetch=self.synthetic_fetch,
            resolve_backend=mock.Mock(return_value="api"),
            generate_review=mock.Mock(side_effect=mod.ValidationError("bad")))
        self.assertEqual(code, 5)

    def test_backend_failure_exits_4(self):
        code, _, err = self.run_main(
            ["--pr", "https://github.com/o/r/pull/1"],
            fetch=self.synthetic_fetch,
            resolve_backend=mock.Mock(return_value="api"),
            generate_review=mock.Mock(side_effect=mod.BackendError("timeout")))
        self.assertEqual(code, 4)

    def test_post_fetch_error_exits_3(self):
        code, _, err = self.run_main(
            ["--pr", "https://github.com/o/r/pull/1", "--post"],
            fetch=self.synthetic_fetch,
            resolve_backend=mock.Mock(return_value="api"),
            generate_review=mock.Mock(
                return_value=mod.normalize_structured(VALID_REVIEW)),
            post_review_comment=mock.Mock(side_effect=mod.FetchError("403")))
        self.assertEqual(code, 3)

    def test_unmatched_path_is_not_called_binary(self):
        files = [{"filename": "weird.py", "status": "modified",
                  "additions": 1, "deletions": 0, "changes": 1, "patch": "x"}]
        code, out, err = self.run_main(
            ["--pr", "https://github.com/o/r/pull/1"],
            fetch=lambda *a: (SYNTHETIC_META, files, "diff --git ??? \nx\n"))
        self.assertEqual(code, 0)
        self.assertIn("could be matched", err)
        self.assertNotIn("binary-only", err)

    def test_real_binary_diff_message(self):
        files = [{"filename": "logo.png", "status": "modified",
                  "additions": 0, "deletions": 0, "changes": 0}]
        binary_diff = ("diff --git a/logo.png b/logo.png\n"
                       "index 7898192..6178079 100644\n"
                       "Binary files a/logo.png and b/logo.png differ\n")
        code, out, err = self.run_main(
            ["--pr", "https://github.com/o/r/pull/1"],
            fetch=lambda *a: (SYNTHETIC_META, files, binary_diff))
        self.assertEqual(code, 0)
        self.assertIn("binary-only", err)

    def test_model_default_is_supported(self):
        self.assertNotIn("claude-sonnet-4-5", open(TOOL_PATH, encoding="utf-8").read())
        self.assertEqual(mod.DEFAULT_API_MODEL, "claude-sonnet-5-5")


# --- real git diff output ----------------------------------------------------

class TestRealGitDiff(unittest.TestCase):
    """Regressions on real `git diff` output: git does NOT quote paths with
    spaces, it C-quotes non-ASCII paths, and binaries print
    "Binary files ... differ"."""

    KNOWN = ["foo bar.py", "caf\u00e9.py", "logo.bin"]

    def test_embedded_real_git_diff(self):
        sections = mod.split_diff_by_file(REAL_GIT_DIFF, known_names=self.KNOWN)
        self.assertIn("foo bar.py", sections)
        self.assertIn("caf\u00e9.py", sections)
        self.assertIn("logo.bin", sections)

        files = [{"filename": name, "status": "modified", "additions": 1,
                  "deletions": 0, "changes": 1, "patch": "x"}
                 for name in self.KNOWN]
        prompt, included, total = mod.build_prompt(
            SYNTHETIC_META, files, REAL_GIT_DIFF,
            total_budget=10 ** 6, per_file_budget=10 ** 6)
        self.assertEqual((included, total), (2, 3))
        self.assertIn("binary file (no textual patch in the diff)", prompt)
        self.assertIn("line1 changed", prompt)

    def test_spaces_path_alone_includes_the_file(self):
        files = [{"filename": "foo bar.py", "status": "modified",
                  "additions": 1, "deletions": 0, "changes": 1, "patch": "x"}]
        prompt, included, total = mod.build_prompt(
            SYNTHETIC_META, files, REAL_GIT_DIFF,
            total_budget=10 ** 6, per_file_budget=10 ** 6)
        self.assertEqual((included, total), (1, 1))

    def test_two_spaced_paths_fallback_without_known_names(self):
        diff = ("diff --git a/foo bar.py b/foo bar.py\n"
                "--- a/foo bar.py\n+++ b/foo bar.py\n"
                "@@ -1 +1 @@\n-a\n+b\n"
                "diff --git a/bar baz.py b/bar baz.py\n"
                "--- a/bar baz.py\n+++ b/bar baz.py\n"
                "@@ -1 +1 @@\n-c\n+d\n")
        sections = mod.split_diff_by_file(diff)
        self.assertEqual(sorted(sections), ["bar baz.py", "foo bar.py"])
        self.assertIn("+b", sections["foo bar.py"])
        self.assertIn("+d", sections["bar baz.py"])

    def test_hunk_marker_only_counts_at_line_start(self):
        binary_like = ("diff --git a/logo@@2.bin b/logo@@2.bin\n"
                       "index 1111111..2222222 100644\n"
                       "GIT binary patch\n")
        self.assertTrue(mod._chunk_is_binary(binary_like))
        textual = ("diff --git a/foo@@bar.py b/foo@@bar.py\n"
                   "--- a/foo@@bar.py\n+++ b/foo@@bar.py\n"
                   "@@ -1 +1 @@\n-a\n+b\n")
        self.assertFalse(mod._chunk_is_binary(textual))

    @unittest.skipUnless(shutil.which("git"), "git is not available")
    def test_live_git_diff(self):
        with tempfile.TemporaryDirectory() as tmp:
            def git(*args):
                subprocess.run(["git"] + list(args), cwd=tmp, check=True,
                               capture_output=True)
            git("init", "-q", ".")
            git("config", "user.name", "tester")
            git("config", "user.email", "tester@example.com")
            git("config", "core.autocrlf", "false")
            for name in self.KNOWN:
                content = bytes([0, 1, 2]) if name == "logo.bin" \
                    else b"line one\n"
                with open(os.path.join(tmp, name), "wb") as handle:
                    handle.write(content)
            git("add", "-A")
            git("commit", "-qm", "init")
            for name in self.KNOWN:
                content = bytes([0, 1, 2, 3]) if name == "logo.bin" \
                    else b"line two\n"
                with open(os.path.join(tmp, name), "wb") as handle:
                    handle.write(content)
            proc = subprocess.run(["git", "diff"], cwd=tmp, capture_output=True)
            diff_text = proc.stdout.decode("utf-8", "replace")

        sections = mod.split_diff_by_file(diff_text, known_names=self.KNOWN)
        for name in ("foo bar.py", "caf\u00e9.py"):
            self.assertIn(name, sections)
            self.assertIn("@@", sections[name])


# --- HTTP robustness ----------------------------------------------------------

class TestHttpRobustness(unittest.TestCase):
    def test_incomplete_read_becomes_fetch_error(self):
        import http.client
        with mock.patch.object(mod, "github_token", return_value=None), \
             mock.patch("time.sleep"), \
             mock.patch.object(mod.urllib.request, "urlopen",
                               side_effect=http.client.IncompleteRead(b"x")):
            with self.assertRaises(mod.FetchError):
                mod.api_get_json("https://api.github.com/x")

    def test_incomplete_read_becomes_backend_error(self):
        import http.client
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "test"}), \
             mock.patch.object(mod.urllib.request, "urlopen",
                               side_effect=http.client.IncompleteRead(b"x")):
            with self.assertRaises(mod.BackendError):
                mod.run_anthropic_api("prompt", None, 10)

    def test_incomplete_read_while_reading_github_error_body(self):
        import http.client
        exc = urllib.error.HTTPError(
            "https://api.github.com/x", 500, "err", {}, None)

        def boom():
            raise http.client.IncompleteRead(b"partial")

        exc.read = boom
        with mock.patch.object(mod, "github_token", return_value=None), \
             mock.patch("time.sleep"), \
             mock.patch.object(mod.urllib.request, "urlopen",
                               side_effect=exc):
            with self.assertRaises(mod.FetchError):
                mod.api_get_json("https://api.github.com/x")

    def test_incomplete_read_while_reading_backend_error_body(self):
        import http.client
        exc = urllib.error.HTTPError(
            "https://api.anthropic.com/v1/messages", 500, "err", {}, None)

        def boom():
            raise http.client.IncompleteRead(b"partial")

        exc.read = boom
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "test"}), \
             mock.patch.object(mod.urllib.request, "urlopen",
                               side_effect=exc):
            with self.assertRaises(mod.BackendError):
                mod.run_anthropic_api("prompt", None, 10)

    def test_max_tokens_with_complete_json_is_incomplete(self):
        payload = {"stop_reason": "max_tokens",
                   "content": [{"type": "text", "text": json.dumps(VALID_REVIEW)}]}
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "test"}), \
             mock.patch.object(mod.urllib.request, "urlopen",
                               return_value=FakeResponse(
                                   json.dumps(payload).encode("utf-8"))):
            with self.assertRaises(mod.ValidationError):
                mod.run_anthropic_api("prompt", None, 10)

    def test_max_tokens_retries_then_fails(self):
        payload = {"stop_reason": "max_tokens",
                   "content": [{"type": "text", "text": json.dumps(VALID_REVIEW)}]}
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "test"}), \
             mock.patch.object(mod.urllib.request, "urlopen",
                               return_value=FakeResponse(
                                   json.dumps(payload).encode("utf-8"))) as urlopen, \
             mock.patch.object(mod.sys, "stderr", io.StringIO()):
            with self.assertRaises(mod.ValidationError):
                mod.generate_review("prompt", "api", None, 10)
        self.assertEqual(urlopen.call_count, 2)

    def test_max_tokens_retry_counts_backend_calls(self):
        with mock.patch.object(mod, "run_anthropic_api",
                               side_effect=mod.ValidationError(
                                   "stopped at max_tokens")) as fake, \
             mock.patch.object(mod.sys, "stderr", io.StringIO()):
            with self.assertRaises(mod.ValidationError):
                mod.generate_review("prompt", "api", None, 10)
        self.assertEqual(fake.call_count, 2)


# --- workflow file -------------------------------------------------------------

class TestWorkflowFile(unittest.TestCase):
    def setUp(self):
        with open(WORKFLOW_PATH, encoding="utf-8") as handle:
            self.text = handle.read()

    def test_fork_check_uses_lowercase_boolean(self):
        self.assertIn('if [ "${IS_FORK:-}" = "true" ]; then', self.text)
        self.assertNotIn('"True"', self.text)

    def test_missing_secret_skips_generation_and_exit_0(self):
        self.assertIn("skipping the review", self.text)
        skip_at = self.text.index("skipping the review")
        call_at = self.text.index("python claude-review/claude-review")
        self.assertLess(skip_at, call_at)

    def test_checkout_does_not_persist_credentials(self):
        self.assertIn("persist-credentials: false", self.text)

    def test_checkout_uses_the_trusted_base_ref(self):
        self.assertIn("github.event.pull_request.base.sha || github.sha",
                      self.text)
        checkout_at = self.text.index("- name: Checkout")
        ref_at = self.text.index("ref: ${{ github.event.pull_request.base.sha",
                                 checkout_at)
        run_at = self.text.index("python claude-review/claude-review")
        self.assertLess(ref_at, run_at)

    def test_continue_on_error_only_on_the_review_step(self):
        occurrences = [line for line in self.text.split("\n")
                       if line.strip().startswith("continue-on-error")]
        self.assertEqual(len(occurrences), 1)
        self.assertTrue(occurrences[0].startswith(" " * 8))

    def test_explicit_permissions(self):
        self.assertIn("permissions:", self.text)
        self.assertIn("pull-requests: write", self.text)
        self.assertIn("contents: read", self.text)


class TestReadmeFile(unittest.TestCase):
    def setUp(self):
        with open(README_PATH, encoding="utf-8") as handle:
            self.text = handle.read()

    def test_windows_profile_uses_add_content(self):
        self.assertNotIn("Set-Content -Path $PROFILE", self.text)
        self.assertIn("Add-Content -Path $PROFILE", self.text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
