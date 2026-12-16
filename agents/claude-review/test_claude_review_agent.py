"""Tests unitaires pour claude_review_agent.py."""

from __future__ import annotations

import unittest
from unittest.mock import patch

import claude_review_agent as cra


class TestClaudeReviewAgent(unittest.TestCase):
    def test_parse_pr_url_valide(self) -> None:
        owner, repo, num = cra.parse_pr_url("https://github.com/octocat/Hello-World/pull/42")
        self.assertEqual((owner, repo, num), ("octocat", "Hello-World", 42))

    def test_parse_pr_url_invalide(self) -> None:
        with self.assertRaises(ValueError):
            cra.parse_pr_url("https://github.com/octocat/Hello-World/issues/42")

    def test_analyze_pr_high_confidence_with_tests(self) -> None:
        info = cra.PRInfo(
            repo_owner="acme",
            repo_name="demo",
            pr_number=10,
            title="Fix parser edge case",
            body="Fixes empty input handling and adds regression test.",
            author="alice",
            state="open",
            base_branch="main",
            head_branch="fix/parser",
            additions=28,
            deletions=6,
            files_changed=[
                {"filename": "src/parser.py", "status": "modified", "additions": 12, "deletions": 6, "patch": "+if not raw:\n+    return {}"},
                {"filename": "tests/test_parser.py", "status": "modified", "additions": 16, "deletions": 0, "patch": "+def test_empty(): pass"},
            ],
        )
        res = cra.analyze_pr(info)
        self.assertEqual(res["confidence"], "High")
        md = cra.generate_review_markdown(info)
        self.assertIn("## Summary of changes", md)
        self.assertIn("## Identified risks", md)
        self.assertIn("## Improvement suggestions", md)
        self.assertIn("## Confidence score", md)

    def test_analyze_pr_detects_security_risks_low_confidence(self) -> None:
        info = cra.PRInfo(
            repo_owner="acme",
            repo_name="api",
            pr_number=99,
            title="Quick integration",
            body="",
            additions=20,
            deletions=0,
            files_changed=[
                {
                    "filename": "app.py",
                    "status": "modified",
                    "additions": 20,
                    "deletions": 0,
                    "patch": "+API_KEY = 'abc1234567890xyz'\n+result = eval(user_input)",
                }
            ],
        )
        res = cra.analyze_pr(info)
        self.assertEqual(res["confidence"], "Low")
        joined = " ".join(res["risks"])
        self.assertIn("Sécurité", joined)
        self.assertIn("eval()", joined)

    def test_main_cli_with_mocked_github_api(self) -> None:
        fake_pr = {
            "title": "Add health endpoint",
            "body": "Adds /health route with unit test.",
            "state": "open",
            "user": {"login": "bob"},
            "base": {"ref": "main"},
            "head": {"ref": "feat/health"},
            "additions": 18,
            "deletions": 2,
        }
        fake_files = [
            {"filename": "server.py", "status": "modified", "additions": 10, "deletions": 2, "patch": "+@app.get('/health')\n+def health(): return {'ok': True}"},
            {"filename": "test_server.py", "status": "added", "additions": 8, "deletions": 0, "patch": "+def test_health(): assert True"},
        ]

        def fake_fetch(url: str, token: str | None = None):
            return fake_files if url.endswith("/files?per_page=100") else fake_pr

        with patch.object(cra, "fetch_json", side_effect=fake_fetch):
            exit_code = cra.main(["--pr", "https://github.com/acme/web/pull/7"])
        self.assertEqual(exit_code, 0)


if __name__ == "__main__":
    unittest.main()
