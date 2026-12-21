#!/usr/bin/env python3
"""Unit tests for claude_review.py — no network, no API keys.

Run: python -m unittest discover -s tests -v
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import claude_review as cr  # noqa: E402

PR = {"title": "Add token refresh", "body": "Refreshes expired tokens.",
      "additions": 120, "deletions": 10, "changedFiles": 2}
FILES = [
    {"filename": "src/auth/token.ts", "status": "modified",
     "additions": 100, "deletions": 10,
     "patch": "@@ -1 +1 @@\n+// TODO: rotate\n+console.log('debug')"},
    {"filename": "src/auth/token.test.ts", "status": "modified",
     "additions": 20, "deletions": 0, "patch": "@@ -1 +1 @@\n+test('refresh')"},
]


class TestParseUrl(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(
            cr.parse_pr_url("https://github.com/o/r/pull/123"), ("o", "r", 123))

    def test_invalid(self):
        with self.assertRaises(ValueError):
            cr.parse_pr_url("https://github.com/o/r/issues/123")
        with self.assertRaises(ValueError):
            cr.parse_pr_url("not-a-url")


class TestHeuristic(unittest.TestCase):
    def test_structure_and_sections(self):
        md = cr.heuristic_review(PR, FILES)
        for section in ("## Review Summary", "### Identified Risks",
                        "### Improvement Suggestions", "### Confidence"):
            self.assertIn(section, md)
        self.assertIn("Low", md)  # heuristic is always Low confidence

    def test_sensitive_paths_flagged(self):
        md = cr.heuristic_review(PR, FILES)
        self.assertIn("src/auth/token.ts", md)
        self.assertIn("authentication/secrets", md)

    def test_missing_tests_and_debug_output(self):
        files = [{"filename": "src/feature.py", "additions": 200,
                  "deletions": 0, "patch": "+print('hi')\n+value = 1"}]
        md = cr.heuristic_review(PR, files)
        self.assertIn("No test files changed", md)
        self.assertIn("Debug output", md)

    def test_clean_small_pr(self):
        files = [{"filename": "src/util.ts", "additions": 3, "deletions": 1,
                  "patch": "@@\n const x = 1"}]
        md = cr.heuristic_review(PR, files)
        self.assertIn("No obvious high-risk areas", md)


class TestDiffAndTemplate(unittest.TestCase):
    def test_diff_truncation_bounds_output(self):
        files = [{"filename": f"f{i}.txt", "patch": "x" * 5000}
                 for i in range(50)]
        diff = cr.build_diff(files, max_chars=1000)
        self.assertLessEqual(len(diff), 1100)
        self.assertIn("[diff truncated]", diff)

    def test_ensure_template_adds_missing_sections(self):
        md = cr.ensure_template("## Review Summary\nhi")
        self.assertIn("### Identified Risks", md)
        self.assertIn("### Confidence", md)

    def test_ensure_template_leaves_complete_review(self):
        full = cr.heuristic_review(PR, FILES)
        self.assertEqual(cr.ensure_template(full), full)


if __name__ == "__main__":
    unittest.main(verbosity=2)
