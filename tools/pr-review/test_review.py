import json
import os
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(__file__)
sys.path.insert(0, HERE)
import claude_review


class TestParseUrl(unittest.TestCase):
    def test_valid(self):
        repo, num = claude_review.parse_pr_url("https://github.com/owner/repo/pull/123")
        self.assertEqual(repo, "owner/repo")
        self.assertEqual(num, 123)

    def test_invalid(self):
        with self.assertRaises(ValueError):
            claude_review.parse_pr_url("https://github.com/owner/repo/issues/1")


class TestAnalyze(unittest.TestCase):
    def _pr(self, **kw):
        base = {"title": "t", "body": "desc", "additions": 10, "deletions": 2, "changed_files": 1}
        base.update(kw)
        return base

    def test_no_tests_risk(self):
        pr = self._pr()
        files = [{"filename": "src/x.py", "patch": ""}]
        res = claude_review.analyze(pr, files)
        self.assertTrue(any("no test files" in r for r in res["risks"]))

    def test_tests_updated_suggestion(self):
        pr = self._pr()
        files = [{"filename": "src/x.py", "patch": ""}, {"filename": "tests/test_x.py", "patch": ""}]
        res = claude_review.analyze(pr, files)
        self.assertTrue(any("Tests updated" in s for s in res["suggestions"]))

    def test_large_pr_risk(self):
        pr = self._pr()
        files = [{"filename": f"f{i}.py", "patch": ""} for i in range(25)]
        res = claude_review.analyze(pr, files)
        self.assertTrue(any("Large PR" in r for r in res["risks"]))

    def test_big_diff_risk(self):
        pr = self._pr(additions=900, deletions=50)
        files = [{"filename": "src/x.py", "patch": ""}]
        res = claude_review.analyze(pr, files)
        self.assertTrue(any("Big diff" in r for r in res["risks"]))

    def test_todo_risk(self):
        pr = self._pr()
        files = [{"filename": "src/x.py", "patch": "+ # TODO fix"}]
        res = claude_review.analyze(pr, files)
        self.assertTrue(any("TODO/FIXME" in r for r in res["risks"]))

    def test_console_log_risk(self):
        pr = self._pr()
        files = [{"filename": "src/x.js", "patch": "+ console.log('x')"}]
        res = claude_review.analyze(pr, files)
        self.assertTrue(any("Debug statement" in r for r in res["risks"]))

    def test_no_false_positive_print_python(self):
        pr = self._pr()
        files = [{"filename": "src/x.py", "patch": "+ print('hello')"}]
        res = claude_review.analyze(pr, files)
        self.assertFalse(any("Debug statement" in r for r in res["risks"]))

    def test_hardcoded_secret_risk(self):
        pr = self._pr()
        files = [{"filename": "src/x.py", "patch": '+ password = "abc123"'}]
        res = claude_review.analyze(pr, files)
        self.assertTrue(any("hardcoded credential" in r for r in res["risks"]))

    def test_secret_mention_not_flagged(self):
        pr = self._pr()
        files = [{"filename": "src/x.py", "patch": "+ # password validation logic"}]
        res = claude_review.analyze(pr, files)
        self.assertFalse(any("hardcoded credential" in r for r in res["risks"]))

    def test_confidence_high(self):
        pr = self._pr()
        files = [{"filename": "src/x.py", "patch": ""}, {"filename": "tests/test_x.py", "patch": ""}]
        res = claude_review.analyze(pr, files)
        self.assertEqual(res["confidence"], "High")

    def test_render_has_sections(self):
        pr = self._pr()
        files = [{"filename": "src/x.py", "patch": ""}]
        res = claude_review.analyze(pr, files)
        text = claude_review.render(res)
        for sec in ("# PR Review", "**Summary:**", "## Risks", "## Suggestions", "**Confidence:**", "## Files changed"):
            self.assertIn(sec, text)


class TestFetchAndMain(unittest.TestCase):
    def test_fetch_pr_pagination(self):
        pr_obj = {"title": "t", "body": "", "additions": 1, "deletions": 1}
        page1 = [{"filename": f"f{i}.py", "patch": ""} for i in range(100)]
        page2 = [{"filename": "last.py", "patch": ""}]
        with mock.patch("claude_review._request", side_effect=[pr_obj, page1, page2]):
            pr, files = claude_review.fetch_pr("o/r", 1)
        self.assertEqual(pr, pr_obj)
        self.assertEqual(len(files), 101)

    def test_main_error_exits(self):
        with mock.patch("claude_review.fetch_pr", side_effect=claude_review.ReviewError("boom")):
            with self.assertRaises(SystemExit) as ctx:
                with mock.patch("sys.argv", ["claude_review.py", "--pr", "https://github.com/o/r/pull/1"]):
                    claude_review.main()
        self.assertNotEqual(ctx.exception.code, 0)


if __name__ == "__main__":
    unittest.main()
