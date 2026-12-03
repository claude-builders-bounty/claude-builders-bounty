#!/usr/bin/env python3
"""Tests for claude-review (no network; no claude CLI required)."""

import importlib.util
import os
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "claude-review" / "claude_review.py"
SPEC = importlib.util.spec_from_file_location("claude_review", str(SCRIPT))
MOD = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MOD)

SAMPLE_DIFF = """diff --git a/app/x.py b/app/x.py
index 111..222 100644
--- a/app/x.py
+++ b/app/x.py
@@ -1,3 +1,4 @@
-def old():
-    return 1
+def new():
+    # TODO: rename callers
+    return 2
+print("ok")
"""

SAMPLE_FILES = [
    {"filename": "app/x.py", "additions": 3, "deletions": 2, "patch": "+def new():\n+    # TODO\n+    return 2\n-def old():\n-    return 1"},
    {"filename": "tests/test_x.py", "additions": 5, "deletions": 0, "patch": "+def test_new(): pass"},
]


class ParseTests(unittest.TestCase):
    def test_parse_pr_url(self):
        self.assertEqual(MOD.parse_pr_url("https://github.com/owner/repo/pull/123"), ("owner", "repo", 123))
        self.assertEqual(MOD.parse_pr_url("https://github.com/a/b.git/pull/9"), ("a", "b.git", 9))

    def test_parse_rejects_non_pr(self):
        with self.assertRaises(MOD.ReviewError):
            MOD.parse_pr_url("https://github.com/owner/repo/issues/5")


class ShapeTests(unittest.TestCase):
    def test_render_markdown_sections(self):
        out = MOD.render_markdown("s", ["r"], ["s1"], "High")
        for marker in ["### Summary", "### Identified risks", "### Improvement suggestions", "### Confidence score: High"]:
            self.assertIn(marker, out)

    def test_confidence_values(self):
        out = MOD.render_markdown("s", [], [], "Medium")
        self.assertIn("Confidence score: Medium", out)

    def test_deterministic_review_shape(self):
        out = MOD.deterministic_review("My PR", "desc", SAMPLE_FILES, SAMPLE_DIFF)
        self.assertIn("### Summary", out)
        self.assertIn("### Identified risks", out)
        self.assertIn("### Improvement suggestions", out)
        self.assertRegex(out, r"### Confidence score: (Low|Medium|High)")
        # summary 2-3 sentences-ish: contains file names + counts
        self.assertIn("app/x.py", out)
        self.assertIn("tests/test_x.py", out)

    def test_unfinished_marker_risk(self):
        out = MOD.deterministic_review("t", "", SAMPLE_FILES, SAMPLE_DIFF)
        self.assertIn("unfinished work marker", out.lower())

    def test_no_tests_changed_adds_risk_and_suggestion(self):
        files = [{"filename": "app/x.py", "additions": 1, "deletions": 0, "patch": "+x"}]
        out = MOD.deterministic_review("t", "", files, "+x")
        self.assertIn("no test", out.lower())
        self.assertIn("test", out.lower())

    def test_secret_pattern_risk(self):
        files = [{"filename": "app/x.py", "additions": 1, "deletions": 0, "patch": "+API_KEY='abc'"}]
        out = MOD.deterministic_review("t", "", files, "+API_KEY='abc'")
        self.assertIn("secret", out.lower())

    def test_empty_change_no_fabrication(self):
        out = MOD.deterministic_review("t", "", [], "")
        self.assertIn("No file changes", out)
        self.assertIn("Confidence score: Low", out)


class LocalDiffTests(unittest.TestCase):
    def test_review_diff_no_network(self):
        with tempfile.NamedTemporaryFile("w", suffix=".diff", delete=False) as fh:
            fh.write(SAMPLE_DIFF); path = fh.name
        try:
            out = MOD.review_diff(path, title="local")
            self.assertIn("### Summary", out)
            self.assertIn("app/x.py", out)
        finally:
            os.unlink(path)

    def test_main_diff_cli(self):
        with tempfile.NamedTemporaryFile("w", suffix=".diff", delete=False) as fh:
            fh.write(SAMPLE_DIFF); path = fh.name
        try:
            rc = MOD.main(["--diff", path])
            self.assertEqual(rc, 0)
        finally:
            os.unlink(path)

    def test_main_rejects_missing(self):
        with self.assertRaises(SystemExit):
            MOD.main([])


class NoClaudeTests(unittest.TestCase):
    def test_claude_returns_none_when_absent(self):
        # claude CLI may or may not exist; never raises
        try:
            r = MOD.claude_review("hi")
            self.assertTrue(r is None or isinstance(r, str))
        except Exception as exc:  # noqa
            self.fail(f"claude_review raised: {exc}")


if __name__ == "__main__":
    unittest.main()
