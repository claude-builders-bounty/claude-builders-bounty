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
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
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
        diff = line + '\n--- "a/caf\\303\\251.py"\n+++ "b/caf\\303\\251.py"\n@@ -1 +1 @@\n-a\n+b\n'
        self.assertEqual(list(mod.split_diff_by_file(diff)), ["caf\u00e9.py"])

    def test_colliding_spaced_paths_keep_both_patches(self):
        names = ["foo b/bar.py", "bar.py b/foo b/bar.py"]
        chunks = [
            "diff --git a/{0} b/{0}\n--- a/{0}\t\n+++ b/{0}\t\n"
            "@@ -1 +1 @@\n-before\n+after{1}\n".format(name, i)
            for i, name in enumerate(names)]
        diff = "".join(chunks)
        for known in (None, names):
            self.assertEqual(mod.split_diff_by_file(diff, known), dict(zip(names, chunks)))
        prompt, included, total = mod.build_prompt(
            SYNTHETIC_META, [{"filename": name} for name in names], diff, 8000, 4000)
        self.assertEqual((included, total), (2, 2))
        for chunk in chunks:
            self.assertIn(chunk, prompt)

    def test_deleted_renamed_and_copied_paths(self):
        deleted = ("diff --git a/foo b/bar.py b/foo b/bar.py\ndeleted file mode 100644\n"
                   "--- a/foo b/bar.py\t\n+++ /dev/null\n@@ -1 +0,0 @@\n-x\n")
        renamed = ("diff --git a/old b/new b/name.py\nsimilarity index 100%\n"
                   "rename from old\nrename to new b/name.py\n")
        copied = ('diff --git a/old "b/caf\\303\\251.py"\nsimilarity index 100%\n'
                  'copy from old\ncopy to "caf\\303\\251.py"\n')
        self.assertEqual(mod.split_diff_by_file(deleted + renamed + copied), {
            "foo b/bar.py": deleted, "new b/name.py": renamed, "caf\u00e9.py": copied})

    def test_hunk_content_cannot_override_file_path(self):
        diff = ("diff --git a/x.py b/x.py\n@@ -1 +1 @@\n"
                "--- a/other.py\n+++ b/other.py\n")
        self.assertEqual(mod.split_diff_by_file(diff), {"x.py": diff})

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

    def test_technical_punctuation_inside_sentences(self):
        for sentence in ("Fixes app.js.", "Uses Python 3.12.", "Checks app.render.js.",
                         "Calls handlers[index]().", "Ships version 1.2.3.",
                         "See https://example.com/a.B?x=1.",
                         "See https://example.com/a?b=1.", "Calls RequestsCookieJar.popitem()."):
            with self.subTest(sentence=sentence):
                summary = [sentence, "Tests pass."]
                self.assertEqual(mod.validate_structured(dict(VALID_REVIEW, summary=summary)), [])

    def test_rejects_short_or_packed_sentences(self):
        for sentence in ("Retry.", "A .", "One change!Two more.", "Is this?Yes indeed.",
                         "(Cache invalidated.) Tests pass.", "Try i.e. something here.",
                         "See https://example.com/a?b=1. Another sentence."):
            with self.subTest(sentence=sentence):
                summary = [sentence, "Tests pass."]
                self.assertTrue(mod.validate_structured(dict(VALID_REVIEW, summary=summary)))

    def test_rejects_block_markup_and_invisible_content_in_all_fields(self):
        for value in ("<pre> Changes follow.", "<!-- Hidden text.", "## Changes follow.",
                      ">Changes follow.", "# Heading here.", "- Changes follow.",
                      "* Changes follow.", "+ Changes follow.", "1. Changes follow.",
                      "1) Changes follow.", "[ref]: https://example.com",
                      "[](https://example.com)", "![alt](url)",
                      "---", "___", "* * *", "\u034f", "\u2800", "\ufe0f", "\u3164",
                      "&nbsp;", "&#x200b;", "Text\u2028here.", "Text\u2029here."):
            for key in ("summary", "risks", "suggestions"):
                with self.subTest(key=key, value=value):
                    items = [value, "Tests pass."] if key == "summary" else [value]
                    payload = json.dumps(dict(VALID_REVIEW, **{key: items}))
                    with self.assertRaises(mod.ValidationError):
                        mod.parse_model_output(payload)

    def test_rejects_inline_links_and_email_autolinks(self):
        for risk in ("[risk]()", "See [risk]()", "[risk](url)", "<123@example.com>"):
            with self.subTest(risk=risk), self.assertRaises(mod.ValidationError):
                mod.parse_model_output(json.dumps(dict(VALID_REVIEW, risks=[risk])))

    def test_indexed_call_survives_parsing_and_rendering(self):
        payload = json.dumps(dict(VALID_REVIEW, risks=["handlers[index]()"]))
        review = mod.parse_model_output(payload)
        self.assertIn(r"- handlers\[index\]()", mod.render_markdown(review).splitlines())

    def test_sentences_cannot_combine_into_a_link_definition(self):
        summary = ["[Changes follow.", "More changes]: https://example.com."]
        with self.assertRaises(mod.ValidationError):
            mod.parse_model_output(json.dumps(dict(VALID_REVIEW, summary=summary)))

    def test_lists_required(self):
        for key in ("risks", "suggestions"):
            for bad in ([], "None identified.", None):
                review = dict(VALID_REVIEW)
                review[key] = bad
                self.assertTrue(mod.validate_structured(review), (key, bad))
        review = dict(VALID_REVIEW, risks=["line1\nline2"])
        self.assertTrue(mod.validate_structured(review))

    def test_confidence_enum(self):
        for bad in ("Mediumish", "high-ish", "", None, 5, "medium", " Low ",
                    "\nHigh\t", "\u2028Medium\u2029"):
            review = dict(VALID_REVIEW, confidence=bad)
            self.assertTrue(mod.validate_structured(review), bad)
        for value in ("Low", "Medium", "High"):
            payload = json.dumps(dict(VALID_REVIEW, confidence=value))
            self.assertEqual(mod.parse_model_output(payload)["confidence"], value)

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

    def test_non_json_numbers_are_rejected(self):
        for constant in ("NaN", "Infinity", "-Infinity"):
            with self.assertRaises(mod.ValidationError):
                mod.extract_json_object('{"confidence": %s}' % constant)

    def test_deep_nesting_is_a_validation_error_not_a_crash(self):
        deep = '{"summary":' + "[" * 5000 + "]" * 5000 + '}'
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

    def test_retries_four_sentences_packed_in_two_entries(self):
        for summary in (['"Cache invalidated." Tests pass.', '"Build completed." Docs follow.'],
                        ["Cache changes.Tests pass.", "Build completes.Docs follow."]):
            bad = json.dumps(dict(VALID_REVIEW, summary=summary))
            with self.subTest(summary=summary), mock.patch.object(
                    mod, "run_anthropic_api", side_effect=[bad, json.dumps(VALID_REVIEW)]) as fake:
                self.assertEqual(mod.generate_review("prompt", "api", None, 10), VALID_REVIEW)
                self.assertEqual(fake.call_count, 2)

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

    def test_post_is_single_attempt_even_on_rate_limit(self):
        with mock.patch.object(mod, "github_token", return_value="token"), \
             mock.patch("time.sleep") as sleep, \
             mock.patch.object(mod.urllib.request, "urlopen", side_effect=http_error(429)) as send:
            with self.assertRaisesRegex(mod.FetchError, "HTTP 429"):
                mod.api_post_json("https://api.github.com/x", {"body": "test"})
            send.assert_called_once()
            sleep.assert_not_called()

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
    def setUp(self):
        env = mock.patch.dict(os.environ, {"CLAUDE_REVIEW_BOT_LOGIN": ""})
        env.start()
        self.addCleanup(env.stop)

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

    @staticmethod
    def comment_pages(count):
        return [[{"id": page * 100 + i, "body": "unrelated", "user": {"login": "other"}}
                 for i in range(1, 101)] for page in range(count)]

    def test_post_then_update_after_one_thousand_comments(self):
        full = self.comment_pages(10)
        existing = {"id": 1001, "body": mod.COMMENT_MARKER + "\r\nfirst",
                    "user": {"login": "bot"}}
        pages = full + [[]] + full + [[existing]]
        with mock.patch.object(mod, "authenticated_login", return_value="bot"), \
             mock.patch.object(mod, "api_get_json", side_effect=pages) as get, \
             mock.patch.object(mod, "api_post_json", return_value={"html_url": "u"}) as post, \
             mock.patch.object(mod, "api_patch_json", return_value={"html_url": "u"}) as patch:
            self.assertTrue(mod.post_review_comment("o", "r", 1, "first")[1])
            self.assertFalse(mod.post_review_comment("o", "r", 1, "second")[1])
        self.assertEqual([call.args[0].split("&page=")[1] for call in get.call_args_list],
                         [str(n) for n in range(1, 12)] * 2)
        post.assert_called_once()
        patch.assert_called_once_with("https://api.github.com/repos/o/r/issues/comments/1001",
                                      {"body": mod.COMMENT_MARKER + "\nsecond"})

    def test_incomplete_comment_scan_never_posts(self):
        with mock.patch.object(mod, "authenticated_login", return_value="bot"), \
             mock.patch.object(mod, "api_get_json",
                               side_effect=self.comment_pages(10) + [mod.FetchError("403")]), \
             mock.patch.object(mod, "api_post_json") as post, self.assertRaises(mod.FetchError):
            mod.post_review_comment("o", "r", 1, "body")
        post.assert_not_called()

    def test_repeated_or_malformed_pages_stop_before_any_write(self):
        first, second = self.comment_pages(2)
        review = {"body": mod.COMMENT_MARKER, "user": {"login": "bot"}}
        bad_pages = [first, first[::-1], [first[-1]], [None], {}, [dict(review)],
                     [dict(review, id=201), None], [dict(review, id=201), first[0]],
                     [dict(review, id=True)], [dict(review, id=0)], [dict(review, id="42")],
                     [dict(review, id=201, body=None)], [dict(review, id=201, user=None)],
                     [dict(review, id=201, user={})], [dict(review, id=201, user="bot")]]
        for index, page in enumerate(bad_pages):
            with self.subTest(case=index), \
                 mock.patch.object(mod, "authenticated_login", return_value="bot"), \
                 mock.patch.object(mod, "api_get_json", side_effect=[first, second, page]), \
                 mock.patch.object(mod, "api_post_json") as post, \
                 mock.patch.object(mod, "api_patch_json") as patch:
                with self.assertRaises(mod.FetchError):
                    mod.post_review_comment("o", "r", 1, "body")
                post.assert_not_called()
                patch.assert_not_called()

    def test_malformed_user_identity_never_posts(self):
        for login in (None, {}, " ", "bot ", 123):
            with self.subTest(login=login), \
                 mock.patch.object(mod, "api_get_json", return_value={"login": login}) as get, \
                 mock.patch.object(mod, "api_post_json") as post:
                with self.assertRaises(mod.FetchError):
                    mod.post_review_comment("o", "r", 1, "body")
                get.assert_called_once_with("https://api.github.com/user")
                post.assert_not_called()

    def test_updates_existing_comment(self):
        comments = [{"id": 42, "body": mod.COMMENT_MARKER + "\nolder",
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
        comments = [{"id": 41, "body": mod.COMMENT_MARKER + "\nolder",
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

    @mock.patch.dict(os.environ, {"CLAUDE_REVIEW_BOT_LOGIN": "github-actions[bot]"})
    def test_explicit_actions_identity_skips_user_lookup(self):
        comments = [
            {"id": 41, "body": mod.COMMENT_MARKER + "\nolder",
             "user": {"login": "someone-else"}},
            {"id": 42, "body": mod.COMMENT_MARKER + "\nolder",
             "user": {"login": "github-actions[bot]"}},
        ]
        with mock.patch.object(mod, "api_get_json", return_value=comments) as get, \
             mock.patch.object(mod, "api_post_json") as post, \
             mock.patch.object(mod, "api_patch_json",
                               return_value={"html_url": "u2"}) as patch:
            url, created = mod.post_review_comment("o", "r", 1, "body")
        get.assert_called_once_with(
            "https://api.github.com/repos/o/r/issues/1/comments?per_page=100&page=1")
        self.assertFalse(created)
        self.assertIn("/issues/comments/42", patch.call_args[0][0])
        post.assert_not_called()

    @mock.patch.dict(os.environ, {"CLAUDE_REVIEW_BOT_LOGIN": "github-actions[bot]"})
    def test_same_bot_quoted_marker_is_never_the_review(self):
        bot = {"login": "github-actions[bot]"}
        example = {"id": 40, "body": "Docs example: " + mod.COMMENT_MARKER, "user": bot}
        review = {"id": 42, "body": mod.COMMENT_MARKER + "\nolder", "user": bot}
        for comments in ([example, review], [example]):
            with self.subTest(comments=comments), \
                 mock.patch.object(mod, "api_get_json", return_value=comments), \
                 mock.patch.object(mod, "api_post_json", return_value={"html_url": "u"}) as post, \
                 mock.patch.object(mod, "api_patch_json", return_value={"html_url": "u"}) as patch:
                _, created = mod.post_review_comment("o", "r", 1, "body")
                if review in comments:
                    self.assertFalse(created)
                    patch.assert_called_once_with("https://api.github.com/repos/o/r/issues/comments/42",
                                                  {"body": mod.COMMENT_MARKER + "\nbody"})
                    post.assert_not_called()
                else:
                    self.assertTrue(created)
                    post.assert_called_once()
                    patch.assert_not_called()

    def test_user_lookup_403_does_not_infer_identity_or_post(self):
        for code, body in ((403, b"rate limit"), (502, b"upstream HTTP 403")):
            with self.subTest(code=code), \
                 mock.patch.object(mod, "github_token", return_value="token"), \
                 mock.patch.object(mod.urllib.request, "urlopen",
                                   side_effect=http_error(code, body)) as request:
                with self.assertRaisesRegex(mod.FetchError, "HTTP %d .*api.github.com/user" % code):
                    mod.post_review_comment("o", "r", 1, "body")
                self.assertEqual(request.call_count, 1)

    def test_user_lookup_error_other_than_403_raises(self):
        err = mod.FetchError("GitHub API HTTP 401 for "
                             "https://api.github.com/user: Bad credentials")
        with mock.patch.object(mod, "api_get_json", side_effect=[err]):
            with self.assertRaises(mod.FetchError):
                mod.find_existing_review_comment("o", "r", 1)

    def test_updates_own_comment_not_a_foreign_one(self):
        comments = [
            {"id": 41, "body": mod.COMMENT_MARKER + "\nolder",
             "user": {"login": "someone-else"}},
            {"id": 42, "body": mod.COMMENT_MARKER + "\nolder",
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
        if fetch is None:
            fetch = AssertionError("fetch should not be called")
        with redirect_stdout(out), redirect_stderr(err), \
             mock.patch.multiple(mod, fetch_pull_request=mock.Mock(side_effect=fetch), **patches):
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

    def test_binary_filename_with_hunk_marker_never_calls_backend(self):
        name = "logo@@2.bin"
        diff = ("diff --git a/{0} b/{0}\nindex 1111111..2222222 100644\n"
                "Binary files a/{0} and b/{0} differ\n").format(name)
        backend = mock.Mock(return_value=json.dumps(VALID_REVIEW))
        code, out, err = self.run_main(
            ["--pr", "o/r#1"], resolve_backend=mock.Mock(return_value="api"),
            fetch=lambda *a: (SYNTHETIC_META, [{"filename": name}], diff),
            run_anthropic_api=backend)
        backend.assert_not_called()
        self.assertEqual((code, out), (0, ""))
        self.assertIn("binary-only", err)

    def test_summary_rendering_matrix(self):
        def run_review(review):
            backend = mock.Mock(return_value=json.dumps(review))
            post = mock.Mock(return_value=("u", True))
            code, out, err = self.run_main(
                ["--pr", "o/r#1", "--post"], fetch=self.synthetic_fetch,
                resolve_backend=mock.Mock(return_value="api"), run_anthropic_api=backend,
                post_review_comment=post)
            return code, out, err, backend, post

        packed = [
            ['"Cache invalidated." Tests pass.', '"Build completed." Docs follow.'],
            ["Cache changes.Tests pass.", "Build completes.Docs follow."],
            ["**Cache invalidated.** Tests pass.", "**Build completed.** Docs follow."],
            ["Cache changes.tests pass.", "Build completes.docs follow."],
            ["Cache changes.È stabile.", "Build completes.È pronto."],
            ["Cache changes。 Tests pass.", "Build completes。 Docs follow."],
            ['Cache changes."Tests pass".', 'Build completes."Docs follow".'],
        ]
        packed.extend([f"Cache changes{mark} Tests pass.", "Build completes."]
                      for mark in ("、", "！", "？", "…", "｡", "۔", "؟", "।", "․", "._", ".~~"))
        packed.extend([first, "Tests pass."] for first in (
            "Cache changes. Tests pass.", "One change!Two more.", "Is this?Yes indeed.",
            "(Cache invalidated.) Tests pass.", "See https://example.com/a?b=1. Tests pass.",
            "See https://example.com/a。Tests pass.", "See https://example.com/a.** Tests pass.",
            "Cache `changes.` Tests pass.", "Cache `changes.Tests pass`.",
            "Cache `changes`.Tests pass.", "Uses `pkg.Class.",
            "Uses ``pkg.Class``.", "Try e.g. something here."))
        packed.extend([f"Cache changes{mark} Tests pass.", f"Build completes{mark} Docs follow."]
                      for mark in ("❗", "❕", "❔", "❓", "⁉", "‽"))
        packed.extend([f"„See https://example.com/a.{quote} Tests pass.",
                       f"„Visit https://example.org/b.{quote} Docs follow."]
                      for quote in ("“", "«", "」", "„", "』", "”**"))
        packed.extend([f"See https://example.com/a.{selector} Tests pass.",
                       f"Visit https://example.org/b.{selector} Docs follow."]
                      for selector in ("\ufe0f", "\ufe00", "\U000e0100", "\u180b"))
        packed.extend([f"Uses {name} in tests.", "Tests pass."] for name in (
            "pkg.Class", "System.Text.Json", "process.env.NODE_ENV", "README.MD", "CookieJar.__iter__"))
        packed.extend([first, "Tests pass."] for first in (
            "Supports e.g. Python builds.", "Uses caches, i.e. local storage.",
            "`Cache changes. Tests pass.`", "Reads src/a`b.js.", "See https://example.com/`abc.",
            "Checks `.env.` in tests.", "Calls `self.clear(cookie.)` here."))
        packed.extend([["`A.` `B.` `C.`", "D.", "E."],
                       ["`A.` `B.` `C.`", "Tests pass.", "Docs follow."]])
        invalid = [dict(VALID_REVIEW, summary=summary) for summary in packed]
        for value in ("Updates `pkg.Class``__iter__` in tests.",
                      "See https://example.com/`a_b`/file.js for details.",
                      "See https://`example.com`/a here.", "Avoid hidden\ufe0f marks."):
            for field in ("summary", "risks", "suggestions"):
                items = [value, "Tests pass."] if field == "summary" else [value]
                invalid.append(dict(VALID_REVIEW, **{field: items}))
        invalid.extend(dict(VALID_REVIEW, risks=[risk]) for risk in (
            "[risk]()", "[risk](url)", "<123@example.com>", "[[risk]]()", "[a [nested] label]()"))
        invalid.extend(dict(VALID_REVIEW, confidence=value) for value in (
            " Low ", "\nHigh\t", "\u2028Medium\u2029", "High\u00a0", "medium", "HIGH"))
        for review in invalid:
            with self.subTest(invalid=review):
                code, out, err, backend, post = run_review(review)
                self.assertEqual((code, out, backend.call_count), (5, "", 2), err)
                self.assertIn("IMPORTANT", backend.call_args.args[0])
                post.assert_not_called()

        sentences = [
            "Uses pkg.Class.", "Uses System.Text.Json.", "Uses process.env.NODE_ENV.",
            "Updates src/Cache.Tests.cs.", "Adds README.MD.", "Fixes app.js.",
            "Handles v1.2.3.", "Uses Python 3.12.", "Checks test/app.render.js.",
            "Calls RequestsCookieJar.popitem().", "Calls RequestsCookieJar.popitem.",
            "Calls handlers[index]().", "Uses __iter__.", "See https://example.com/a.B?x=1.",
            "See https://example.com/a?b=1.", "Ships version 1.2.3.", "Coverage good?",
            "Checks app.render.js.", "Uses v1.2.3 with defaults.", "Checks src/Cache.Tests.cs first.",
            "See https://example.com/a.B?x=1 for details.",
        ]
        identifiers = ("pkg.Class", "System.Text.Json", "process.env.NODE_ENV",
                       "src/Cache.Tests.cs", "README.MD", "RequestsCookieJar.popitem",
                       "handlers[index]()", "__iter__", "CookieJar.__iter__")
        sentences.extend(f"Uses `{name}` in tests." for name in identifiers)
        cases = [dict(VALID_REVIEW, summary=[sentence, "Tests pass."]) for sentence in sentences]
        for name in (".env", ".gitignore", ".github/workflows/test.yml", "src/.config/.env.local",
                     "self.clear(cookie.domain,cookie.path,cookie.name)", "std::vector"):
            text = f"Checks `{name}` in tests."
            cases.append(dict(VALID_REVIEW, summary=[text, "Tests pass."],
                              risks=[text], suggestions=[text]))
        for url in ("https://github.com/acme/lib/blob/main/test_requests.py",
                    "https://example.com/a_b", "https://example.com/?q=foo_bar",
                    "https://example.com/a~b", "https://example.com/a*b",
                    "https://example.com/?q[]=1", "https://example.com/a__b__",
                    "https://example.com/a~", "https://example.com/a*",
                    "https://example.com/path(a_b)", "https://example.com/a[0]",
                    "https://example.com/a_b?q=first_name&alt=a~b"):
            cases.append(dict(VALID_REVIEW, summary=[f"Fixes {url}.", "Tests pass."],
                              risks=[f"Test __iter__ at {url}."],
                              suggestions=[f"Check {url} with `pkg.Class`."]))
        literals = ["handlers[index]()", "see[risk]()", "__iter__", "CookieJar.__iter__"]
        cases.append(dict(VALID_REVIEW, confidence="Low", risks=literals,
                          suggestions=[f"Use `{name}`." for name in literals]))
        for _, example in self.example_reviews():
            self.assertEqual(len(example["summary"]), 3)
            cases.append(example)

        rendered = []
        for review in cases:
            with self.subTest(valid=review):
                code, markdown, err, backend, post = run_review(review)
                self.assertEqual(code, 0, err)
                backend.assert_called_once()
                post.assert_called_once()
                self.assertTrue(post.call_args.args[-1].endswith(markdown.rstrip()))
                rendered.append((markdown, review))
                # Check literal delimiters even when running without Node.
                lines = markdown.splitlines()
                for token in re.findall(r"`[^`]+`", " ".join(review["summary"])):
                    self.assertIn(token, lines[1])
                if review["risks"] == literals:
                    self.assertEqual(lines[4:8], [r"- handlers\[index\]()", r"- see\[risk\]()",
                                                 r"- \_\_iter\_\_", r"- CookieJar.\_\_iter\_\_"])
                    for name in literals:
                        self.assertIn(f"- Use `{name}`.", lines)
        self.check_gfm(rendered)

    def test_autolink_destinations(self):
        rendered = []
        for url in ("https://example.org/api?delimiter=(",
                    "https://example.org/People?$filter=Name%20eq%20'Alice_Smith'",
                    "https://example.org/api?delimiter=,",
                    "https://example.org/api?delimiter=:",
                    "https://example.org/api?delimiter=;",
                    "http://[::1]:8080/a_b", "http://[::1]",
                    "https://example.org/a(b_(c))"):
            with self.subTest(url=url):
                review = dict(VALID_REVIEW, summary=[f"Checks {url} for updates.", "Tests pass."],
                              risks=[f"See {url}, then retry."], suggestions=[f"Check {url}."])
                self.assertEqual(mod.validate_structured(review), [])
                markdown = mod.render_markdown(review)
                self.assertEqual(re.findall(r"<(https?://[^>]+)>", markdown), [url] * 3)
                rendered.append((markdown, review, [url] * 3))
        self.assertEqual(mod._inline_markdown("See (https://example.org/a(b))."),
                         "See (<https://example.org/a(b)>).")
        self.check_gfm(rendered)

    def test_quoted_autolink_destinations(self):
        rendered = []
        for text, url in (
                ("See 'https://example.com/docs?lang=en'.", "https://example.com/docs?lang=en"),
                ("See „https://example.com/docs“.", "https://example.com/docs"),
                ("See 'https://example.org/People?$filter=Name%20eq%20'Alice_Smith''.",
                 "https://example.org/People?$filter=Name%20eq%20'Alice_Smith'"),
                ("See https://example.org/api?delimiter='.", "https://example.org/api?delimiter='")):
            with self.subTest(text=text):
                review = dict(VALID_REVIEW, summary=["Checks links.", "Tests pass."],
                              risks=[text], suggestions=[text])
                self.assertEqual(mod.validate_structured(review), [])
                markdown = mod.render_markdown(review)
                self.assertEqual(markdown.count(text.replace(url, f"<{url}>")), 2)
                rendered.append((markdown, review, [url, url]))
        self.check_gfm(rendered)

    @staticmethod
    def check_gfm(rendered):
        if os.environ.get("CLAUDE_REVIEW_TEST_GFM") == "1":
            script = Path(__file__).with_name("check_gfm.mjs").read_text(encoding="utf-8")
            subprocess.run(["node", "--input-type=module", "-e", script],
                           input=json.dumps(rendered).encode(), check=True)

    def example_reviews(self):
        examples = Path(TOOL_PATH).parent / "examples"
        for filename in ("expressjs-express-pr-7626-review.md", "psf-requests-pr-7513-review.md"):
            expected = (examples / filename).read_text(encoding="utf-8")
            summary, risks, suggestions, confidence = expected.split("\n\n")
            yield expected, {
                "summary": re.split(r"(?<=[.!?])\s+", summary.splitlines()[1]),
                "risks": [line[2:] for line in risks.splitlines()[1:]],
                "suggestions": [line[2:] for line in suggestions.splitlines()[1:]],
                "confidence": confidence.split()[-1],
            }

    def test_committed_examples_round_trip(self):
        for expected, example in self.example_reviews():
            with self.subTest(summary=example["summary"]), tempfile.TemporaryDirectory() as tmp:
                target = Path(tmp) / "review.md"
                payload = json.dumps(example)
                review = mod.parse_model_output(payload)
                self.assertEqual(mod.render_markdown(review) + "\n", expected)
                backend = mock.Mock(return_value=payload)
                code, out, err = self.run_main(
                    ["--pr", "o/r#1", "--output", str(target)], fetch=self.synthetic_fetch,
                    resolve_backend=mock.Mock(return_value="api"), run_anthropic_api=backend)
                self.assertEqual(code, 0, err)
                self.assertEqual(out, expected)
                self.assertEqual(target.read_bytes(), expected.encode("utf-8"))
                backend.assert_called_once()

    def test_unsafe_review_cannot_reach_post(self):
        for value in ("---", "<pre> Swallows other sections.", "## Another heading"):
            backend = mock.Mock(return_value=json.dumps(dict(VALID_REVIEW, risks=[value])))
            post = mock.Mock(return_value=("u", True))
            code, out, err = self.run_main(
                ["--pr", "o/r#1", "--post"], fetch=self.synthetic_fetch,
                resolve_backend=mock.Mock(return_value="api"), run_anthropic_api=backend,
                post_review_comment=post)
            self.assertEqual((code, out), (5, ""), err)
            self.assertEqual(backend.call_count, 2)
            post.assert_not_called()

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

    @mock.patch.dict(os.environ, {"CLAUDE_REVIEW_BOT_LOGIN": "bot"})
    def test_lost_post_response_is_not_retried(self):
        comments = TestPosting.comment_pages(10) + [[]]
        writes = []

        def transport(request, **kwargs):
            if request.get_method() == "GET":
                page = int(request.full_url.split("&page=")[1])
                return FakeResponse(json.dumps(comments[page - 1]).encode())
            writes.append(request.get_method())
            if request.get_method() == "POST":
                comments[-1].append({"id": 1001, "user": {"login": "bot"},
                                     "body": json.loads(request.data)["body"]})
                raise ConnectionResetError("response lost")
            self.assertTrue(request.full_url.endswith("/issues/comments/1001"))
            return FakeResponse(b'{"html_url":"u"}')

        def publish():
            return self.run_main(
                ["--pr", "o/r#1", "--post"], fetch=self.synthetic_fetch,
                resolve_backend=mock.Mock(return_value="api"),
                generate_review=mock.Mock(return_value=VALID_REVIEW))

        with mock.patch.object(mod, "github_token", return_value="token"), \
             mock.patch.object(mod.urllib.request, "urlopen", side_effect=transport), \
             mock.patch("time.sleep"):
            code, out, err = publish()
            self.assertEqual((code, out, writes), (3, "", ["POST"]))
            self.assertIn("may have been created", err)
            self.assertEqual(publish()[0], 0)
            self.assertEqual(writes, ["POST", "PATCH"])

    def test_malformed_comment_response_exits_3_without_retry(self):
        for method, existing_id in (("POST", None), ("PATCH", 42)):
            for body in (b"", b"{", b"null", b"[]", b"{}", b'{"message":"not created"}',
                         b'{"html_url":42}', b'{"html_url":" "}'):
                with self.subTest(method=method, body=body), \
                     mock.patch.object(mod.urllib.request, "urlopen",
                                       return_value=FakeResponse(body)) as send:
                    code, out, err = self.run_main(
                        ["--pr", "o/r#1", "--post"], fetch=self.synthetic_fetch,
                        resolve_backend=mock.Mock(return_value="api"),
                        generate_review=mock.Mock(return_value=VALID_REVIEW),
                        github_token=mock.Mock(return_value="token"),
                        find_existing_review_comment=mock.Mock(return_value=existing_id))
                    self.assertEqual((code, out), (3, ""), err)
                    self.assertIn("response", err)
                    self.assertIn("Check the PR before retrying", err)
                    if method == "POST":
                        self.assertIn("may have been created", err)
                    send.assert_called_once()
                    self.assertEqual(send.call_args.args[0].get_method(), method)

    def test_post_fetch_error_exits_3(self):
        code, _, err = self.run_main(
            ["--pr", "https://github.com/o/r/pull/1", "--post"],
            fetch=self.synthetic_fetch,
            resolve_backend=mock.Mock(return_value="api"),
            generate_review=mock.Mock(
                return_value=mod.normalize_structured(VALID_REVIEW)),
            post_review_comment=mock.Mock(side_effect=mod.FetchError("403")))
        self.assertEqual(code, 3)

    @mock.patch.dict(os.environ, {"CLAUDE_REVIEW_BOT_LOGIN": ""})
    def test_user_lookup_403_stops_before_post(self):
        get = mock.Mock(side_effect=mod.FetchError("HTTP 403 for /user: rate limit"))
        post, patch = mock.Mock(), mock.Mock()
        code, out, err = self.run_main(
            ["--pr", "o/r#1", "--post"], fetch=self.synthetic_fetch,
            resolve_backend=mock.Mock(return_value="api"),
            generate_review=mock.Mock(return_value=VALID_REVIEW),
            api_get_json=get, api_post_json=post, api_patch_json=patch)
        self.assertEqual((code, out), (3, ""))
        self.assertIn("HTTP 403 for /user", err)
        get.assert_called_once_with("https://api.github.com/user")
        post.assert_not_called()
        patch.assert_not_called()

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
        self.assertNotIn("claude-sonnet-4-5", Path(TOOL_PATH).read_text(encoding="utf-8"))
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

    def test_socket_failure_reading_http_error_preserves_status(self):
        for failure in (TimeoutError, ConnectionResetError):
            for error, call, args in (
                    (mod.FetchError, mod.api_get_json, ("https://api.github.com/x",)),
                    (mod.BackendError, mod.run_anthropic_api, ("prompt", None, 10))):
                exc = http_error(500)
                exc.read = mock.Mock(side_effect=failure)
                with self.subTest(failure=failure, call=call), \
                     mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "test"}), \
                     mock.patch.object(mod, "github_token", return_value=None), \
                     mock.patch.object(mod.urllib.request, "urlopen", side_effect=exc):
                    with self.assertRaisesRegex(error, "HTTP 500"):
                        call(*args)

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

    def test_workflow_declares_actions_identity(self):
        self.assertIn('CLAUDE_REVIEW_BOT_LOGIN: "github-actions[bot]"', self.text)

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
