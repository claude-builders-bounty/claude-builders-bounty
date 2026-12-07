#!/usr/bin/env python3
"""Tests for pr_review: python3 -m unittest discover -s tests -p 'test_*.py'"""

import io
import json
import shutil
import sys
import tempfile
import unittest
import urllib.error
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pr_review as pr  # noqa: E402

SCHEMA = json.loads((ROOT / "schema" / "review.schema.json").read_text(encoding="utf-8"))
SYSTEM = (ROOT / "prompts" / "system.md").read_text(encoding="utf-8")

DIFF = """diff --git a/app.py b/app.py
index 1111111..2222222 100644
--- a/app.py
+++ b/app.py
@@ -10,4 +10,6 @@ def main():
     pass
-    old()
+    value = eval(user_input)
+    print(value)
+    # TODO: add tests
     return 0
"""


def valid_review():
    return {
        "verdict": "comment",
        "summary": "One nit in the changed function; nothing blocking.",
        "findings": [
            {
                "severity": "nit",
                "file": "app.py",
                "line": 12,
                "category": "style",
                "message": "print() left in library code",
            }
        ],
    }


class AddedLinesTest(unittest.TestCase):
    def test_uses_new_file_line_numbers(self):
        lines = pr.added_lines(DIFF)
        self.assertEqual([item["line"] for item in lines], [11, 12, 13])
        self.assertTrue(all(item["file"] == "app.py" for item in lines))

    def test_skips_removed_lines_and_headers(self):
        diff = (
            "--- a/x.py\n+++ b/x.py\n@@ -1,2 +1,2 @@\n-old = 1\n+new = 2\n context\n"
        )
        self.assertEqual([item["text"] for item in pr.added_lines(diff)], ["new = 2"])

    def test_deleted_file_contributes_nothing(self):
        diff = "@@ -1 +0,0 @@\n-x = 1\n"
        self.assertEqual(pr.added_lines(diff), [])

    def test_added_line_starting_with_pluses_is_data_not_a_header(self):
        diff = (
            "diff --git a/site.md b/site.md\n"
            "--- a/site.md\n"
            "+++ b/site.md\n"
            "@@ -1,1 +1,2 @@\n"
            " title\n"
            "+++ not a header\n"
        )
        self.assertEqual(
            pr.added_lines(diff),
            [{"file": "site.md", "line": 2, "text": "++ not a header"}],
        )

    def test_hunk_counters_end_the_hunk(self):
        diff = (
            "diff --git a/a.py b/a.py\n"
            "--- a/a.py\n"
            "+++ b/a.py\n"
            "@@ -1,1 +1,1 @@\n"
            "-old\n"
            "+new\n"
            "diff --git a/b.py b/b.py\n"
            "--- a/b.py\n"
            "+++ b/b.py\n"
            "@@ -5,1 +5,1 @@\n"
            "-x\n"
            "+y\n"
        )
        self.assertEqual(
            [item["file"] for item in pr.added_lines(diff)], ["a.py", "b.py"]
        )


class ValidateTest(unittest.TestCase):
    def test_accepts_valid_review(self):
        self.assertEqual(pr.validate(valid_review(), SCHEMA), [])

    def test_rejects_missing_required_property(self):
        bad = valid_review()
        del bad["summary"]
        self.assertTrue(any("missing required property" in e for e in pr.validate(bad, SCHEMA)))

    def test_rejects_extra_property(self):
        bad = valid_review()
        bad["confidence"] = 0.9
        self.assertTrue(any("unexpected property" in e for e in pr.validate(bad, SCHEMA)))

    def test_rejects_unknown_verdict(self):
        bad = valid_review()
        bad["verdict"] = "lgtm"
        self.assertTrue(any("is not one of" in e for e in pr.validate(bad, SCHEMA)))

    def test_rejects_zero_line(self):
        bad = valid_review()
        bad["findings"][0]["line"] = 0
        self.assertTrue(any("minimum" in e for e in pr.validate(bad, SCHEMA)))

    def test_rejects_short_message(self):
        bad = valid_review()
        bad["findings"][0]["message"] = "bad"
        self.assertTrue(any("shorter than" in e for e in pr.validate(bad, SCHEMA)))

    def test_rejects_wrong_type(self):
        bad = valid_review()
        bad["findings"] = "none"
        self.assertTrue(any("expected array" in e for e in pr.validate(bad, SCHEMA)))


class ExtractJsonTest(unittest.TestCase):
    def test_plain_json(self):
        self.assertEqual(pr.extract_json('{"a": 1}'), {"a": 1})

    def test_fenced_json(self):
        self.assertEqual(pr.extract_json('Here you go:\n```json\n{"a": 1}\n```\n'), {"a": 1})

    def test_json_inside_prose(self):
        text = 'Sure! {"verdict": "approve", "summary": "ok ok ok", "findings": []} Done.'
        self.assertEqual(pr.extract_json(text)["verdict"], "approve")

    def test_no_json_raises(self):
        with self.assertRaises(pr.ReviewError):
            pr.extract_json("I could not review this.")

    def test_string_with_brace_does_not_break_scan(self):
        text = '{"note": "a } inside a string", "verdict": "approve"}'
        self.assertEqual(pr.extract_json(text)["note"], "a } inside a string")


class StubReviewTest(unittest.TestCase):
    def test_flags_eval_as_blocker(self):
        result = pr.stub_review(DIFF)
        self.assertEqual(result["verdict"], "request_changes")
        blockers = [f for f in result["findings"] if f["severity"] == "blocker"]
        self.assertEqual(len(blockers), 1)
        self.assertEqual(blockers[0]["line"], 11)
        self.assertEqual(pr.validate(result, SCHEMA), [])

    def test_clean_diff_approves(self):
        diff = "--- a/a.py\n+++ b/a.py\n@@ -1 +1,2 @@\n x = 1\n+y = 2\n"
        result = pr.stub_review(diff)
        self.assertEqual(result["verdict"], "approve")
        self.assertEqual(result["findings"], [])

    def test_report_is_deterministic(self):
        self.assertEqual(pr.stub_review(DIFF), pr.stub_review(DIFF))


class ReviewLoopTest(unittest.TestCase):
    def test_retries_with_validator_errors(self):
        answers = [json.dumps({"verdict": "approve"}), json.dumps(valid_review())]
        calls = []

        def provider(prompt):
            calls.append(prompt)
            return answers[len(calls) - 1]

        result = pr.review(DIFF, provider, SCHEMA, SYSTEM)
        self.assertEqual(result["verdict"], "comment")
        self.assertEqual(len(calls), 2)
        self.assertIn("rejected by the schema validator", calls[1])

    def test_gives_up_after_two_invalid_answers(self):
        provider = lambda _prompt: json.dumps({"verdict": "approve"})
        with self.assertRaises(pr.ReviewError) as caught:
            pr.review(DIFF, provider, SCHEMA, SYSTEM)
        self.assertTrue(caught.exception.errors)

    def test_coerces_approve_with_blocker(self):
        review = valid_review()
        review["verdict"] = "approve"
        review["findings"][0]["severity"] = "blocker"
        self.assertEqual(pr.enforce_verdict(review)["verdict"], "request_changes")

    def test_missing_api_key_is_a_clear_error(self):
        import os
        from unittest import mock

        with mock.patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(pr.ReviewError):
                pr.anthropic_provider("hi", "claude-sonnet-4-5")


class CliTest(unittest.TestCase):
    def _run(self, diff_text, *extra):
        directory = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, directory, True)
        diff = directory / "pr.diff"
        diff.write_text(diff_text, encoding="utf-8")
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = pr.main(["--diff", str(diff), *extra])
        return code, out.getvalue(), err.getvalue()

    def test_stub_roundtrip_writes_valid_json(self):
        code, out, _ = self._run(DIFF, "--provider", "stub")
        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertEqual(payload["verdict"], "request_changes")
        self.assertEqual(pr.validate(payload, SCHEMA), [])

    def test_empty_diff_is_a_usage_error(self):
        code, _, err = self._run("   \n", "--provider", "stub")
        self.assertEqual(code, 2)
        self.assertIn("empty diff", err)

    def test_invalid_model_output_exits_one(self):
        code, _, err = self._run(DIFF, "--provider", "anthropic")
        self.assertEqual(code, 1)
        self.assertIn("ANTHROPIC_API_KEY", err)

    def test_missing_schema_is_a_usage_error_not_a_traceback(self):
        code, _, err = self._run(DIFF, "--provider", "stub",
                                 "--schema", str(Path(tempfile.mkdtemp()) / "nope.json"))
        self.assertEqual(code, 2)
        self.assertIn("cannot read schema", err)

    def test_bom_schema_is_accepted(self):
        directory = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, directory, True)
        diff = directory / "pr.diff"
        diff.write_text(DIFF, encoding="utf-8")
        schema_text = json.dumps(
            json.loads((ROOT / "schema" / "review.schema.json").read_text(encoding="utf-8"))
        )
        bom = directory / "schema.json"
        bom.write_bytes(b"\xef\xbb\xbf" + schema_text.encode("utf-8"))
        out = io.StringIO()
        with redirect_stdout(out):
            code = pr.main(["--diff", str(diff), "--provider", "stub", "--schema", str(bom)])
        self.assertEqual(code, 0)


class RenderTest(unittest.TestCase):
    def _review(self, verdict="request_changes", severities=("blocker",)):
        findings = [
            {
                "severity": severity,
                "file": "a.py",
                "line": index,
                "category": "correctness",
                "message": f"problem {index}",
                "suggestion": f"fix {index}",
            }
            for index, severity in enumerate(severities, start=1)
        ]
        return {"verdict": verdict, "summary": "Changes to the client.", "findings": findings}

    def test_confidence_from_worst_finding(self):
        self.assertEqual(pr.confidence(self._review(severities=("blocker",))), "Low")
        self.assertEqual(pr.confidence(self._review(severities=("major",))), "Medium")
        self.assertEqual(pr.confidence(self._review(severities=("minor", "nit"))), "High")
        self.assertEqual(
            pr.confidence({"verdict": "approve", "summary": "ok", "findings": []}), "High"
        )

    def test_markdown_has_the_four_sections(self):
        text = pr.render_markdown(
            self._review(severities=("blocker", "minor")),
            {"title": "Add retry", "url": "https://x/pr/1"},
        )
        for heading in (
            "## AI review",
            "### Summary of changes",
            "### Risks",
            "### Suggestions",
            "### Confidence: **Low**",
        ):
            self.assertIn(heading, text)
        self.assertIn("`a.py:1`", text)
        self.assertIn("Add retry", text)

    def test_risks_only_contains_major_and_blocker(self):
        text = pr.render_markdown(self._review(severities=("blocker", "minor", "nit")))
        risks = text.split("### Risks")[1].split("### Suggestions")[0]
        self.assertIn("blocker", risks)
        self.assertNotIn("`a.py:2`", risks)

    def test_suggestions_do_not_duplicate_risks(self):
        text = pr.render_markdown(self._review(severities=("blocker", "major", "minor")))
        suggestions = text.split("### Suggestions")[1]
        self.assertIn("`a.py:3`", suggestions)
        self.assertNotIn("`a.py:1`", suggestions)
        self.assertNotIn("`a.py:2`", suggestions)

    def test_suggestion_falls_back_to_message(self):
        review = {
            "verdict": "comment",
            "summary": "x",
            "findings": [
                {
                    "severity": "nit",
                    "file": "b.py",
                    "line": 7,
                    "category": "style",
                    "message": "prefer f-string",
                }
            ],
        }
        self.assertIn("prefer f-string", pr.render_markdown(review))


class FetchPrDiffTest(unittest.TestCase):
    @mock.patch("pr_review.urllib.request.urlopen")
    def test_parses_url_and_reads_diff_and_meta(self, urlopen):
        diff_body = io.BytesIO(b"diff --git a/x b/x\n")
        meta_body = io.BytesIO(
            json.dumps({"title": "Fix x", "html_url": "https://github.com/o/r/pull/9"}).encode()
        )
        urlopen.side_effect = [diff_body, meta_body]
        diff, meta = pr.fetch_pr_diff("https://github.com/o/r/pull/9")
        self.assertIn("diff --git", diff)
        self.assertEqual(meta["title"], "Fix x")
        self.assertEqual(meta["url"], "https://github.com/o/r/pull/9")

    def test_rejects_non_pr_urls(self):
        with self.assertRaises(pr.ReviewError):
            pr.fetch_pr_diff("https://github.com/o/r/issues/9")

    @mock.patch("pr_review.urllib.request.urlopen")
    def test_api_error_is_review_error(self, urlopen):
        urlopen.side_effect = urllib.error.HTTPError("u", 404, "Not Found", {}, None)
        with self.assertRaises(pr.ReviewError):
            pr.fetch_pr_diff("https://github.com/o/r/pull/1")


class MarkdownCliTest(unittest.TestCase):
    def test_format_markdown_from_stdin(self):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch("pr_review.read_diff", return_value=DIFF), redirect_stdout(
            out
        ), redirect_stderr(err):
            code = pr.main(["--diff", "-", "--provider", "stub", "--format", "markdown"])
        self.assertEqual(code, 0)
        text = out.getvalue()
        self.assertIn("## AI review", text)
        self.assertIn("### Risks", text)
        self.assertIn("### Confidence:", text)


if __name__ == "__main__":
    unittest.main()
