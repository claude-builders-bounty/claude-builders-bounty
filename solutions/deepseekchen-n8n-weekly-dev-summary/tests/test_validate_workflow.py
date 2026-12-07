#!/usr/bin/env python3
"""Tests for the shipped n8n workflow and validate_workflow.

Run: python3 -m unittest discover -s tests -p 'test_*.py'
"""

import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import validate_workflow as vw  # noqa: E402

WORKFLOW = json.loads((ROOT / "weekly-dev-summary.json").read_text(encoding="utf-8"))
BY_NAME = {node["name"]: node for node in WORKFLOW["nodes"]}

FETCH_NODES = ("Merged PRs", "Commits", "Closed issues")
HTTP_NODES = ("Merged PRs", "Commits", "Closed issues", "Claude", "Post to Slack webhook")


def node(name):
    return BY_NAME[name]


def code_of(name):
    return node(name)["parameters"]["jsCode"]


class RealWorkflowTest(unittest.TestCase):
    def test_shipped_workflow_is_valid(self):
        self.assertEqual(vw.validate(WORKFLOW), [])

    def test_shipped_workflow_has_the_expected_chain(self):
        names = [item["name"] for item in WORKFLOW["nodes"]]
        self.assertEqual(len(names), 10)
        self.assertEqual(names[0], "Every Friday 17:00")
        self.assertEqual(names[-1], "Post to Slack webhook")
        self.assertIn("Closed issues", names)

    def test_schedule_is_friday_1700(self):
        interval = node("Every Friday 17:00")["parameters"]["rule"]["interval"][0]
        self.assertEqual(interval["triggerAtDay"], [5])
        self.assertEqual(interval["triggerAtHour"], 17)
        self.assertEqual(interval["triggerAtMinute"], 0)

    def test_transient_failures_are_retried(self):
        for name in HTTP_NODES:
            current = node(name)
            self.assertEqual(current["type"], "n8n-nodes-base.httpRequest", name)
            self.assertTrue(current["retryOnFail"], name)
            self.assertEqual(current["maxTries"], 3, name)
            self.assertEqual(current["waitBetweenTries"], 5000, name)

    def test_every_github_fetch_runs_once_and_outputs_data(self):
        # executeOnce stops the Commits -> Closed issues fan-out (one execution
        # and one search request per commit); alwaysOutputData keeps Digest
        # reachable on a week with zero commits.
        for name in FETCH_NODES:
            current = node(name)
            self.assertIs(current.get("executeOnce"), True, name)
            self.assertIs(current.get("alwaysOutputData"), True, name)

    def test_digest_reads_all_items_not_first(self):
        digest = code_of("Digest")
        self.assertIn("$(name).all()", digest)
        self.assertIn("allJson('Merged PRs')", digest)
        self.assertIn("allJson('Commits')", digest)
        self.assertIn("allJson('Closed issues')", digest)
        for name in FETCH_NODES:
            self.assertNotIn("$('%s').first()" % name, digest, name)
        # A single commit is one item, so the code must flatten items rather
        # than call .map() on the first item's json.
        self.assertIn("flatMap(asItems)", digest)

    def test_digest_handles_search_objects_and_empty_commits(self):
        digest = code_of("Digest")
        # Search responses are { total_count, items }, not bare arrays.
        self.assertIn("Array.isArray(value.items)", digest)
        # alwaysOutputData yields {} on a quiet week: treat it as zero records.
        self.assertIn("Object.keys(value).length ? [value] : []", digest)

    def test_contributors_keep_prs_and_commits_separate(self):
        digest = code_of("Digest")
        self.assertIn("const prAuthors = tally(prList, 'author')", digest)
        self.assertIn("const commitAuthors = tally(commitList, 'author')", digest)
        self.assertIn("contributors: { prAuthors: prAuthors, commitAuthors: commitAuthors }", digest)
        self.assertNotIn("const authors = {}", digest)
        self.assertNotIn("activity", digest)

        fmt = code_of("Format for Slack")
        self.assertIn("contributors.prAuthors", fmt)
        self.assertIn("contributors.commitAuthors", fmt)
        self.assertIn("Top PR authors (GitHub login)", fmt)
        self.assertIn("Top commit authors (git name)", fmt)

    def test_delivery_is_a_slack_webhook_http_post(self):
        delivery = node("Post to Slack webhook")
        params = delivery["parameters"]
        self.assertEqual(delivery["type"], "n8n-nodes-base.httpRequest")
        self.assertEqual(params["method"], "POST")
        self.assertIn("$env.SLACK_WEBHOOK_URL", params["url"])
        self.assertIs(params["sendBody"], True)
        self.assertEqual(params["specifyBody"], "json")
        self.assertEqual(params["jsonBody"], "={{ JSON.stringify({ text: $json.markdown }) }}")
        # Slack incoming webhooks answer with the plain text `ok`, not JSON; the
        # node must accept a text response or every real run errors after posting.
        self.assertEqual(
            params["options"]["response"]["response"]["responseFormat"], "text"
        )

        raw = json.dumps(WORKFLOW)
        self.assertNotIn("n8n-nodes-base.slack", raw)
        self.assertNotIn("slackApi", raw)
        self.assertNotIn("SLACK_CHANNEL_ID", raw)
        self.assertNotIn("REPLACE_", raw)

    def test_all_configuration_comes_from_process_env(self):
        assignments = {
            item["name"]: item["value"]
            for item in node("Set window")["parameters"]["assignments"]["assignments"]
        }
        self.assertIn("$env.GITHUB_REPO", assignments["repo"])
        self.assertIn("$env.SUMMARY_LANGUAGE", assignments["language"])

        for name in FETCH_NODES:
            headers = node(name)["parameters"]["headerParameters"]["parameters"]
            auth = [h["value"] for h in headers if h["name"] == "Authorization"]
            self.assertTrue(auth and "$env.GITHUB_TOKEN" in auth[0], name)

        self.assertIn("$env.ANTHROPIC_API_KEY", json.dumps(node("Claude")))
        self.assertIn("$env.SLACK_WEBHOOK_URL", json.dumps(node("Post to Slack webhook")))
        raw = (ROOT / "weekly-dev-summary.json").read_text(encoding="utf-8")
        self.assertNotIn("$vars.", raw)
        self.assertNotIn("REPLACE_", raw)

    def test_language_and_model_defaults(self):
        self.assertIn("$env.SUMMARY_LANGUAGE", json.dumps(node("Set window")))
        prompt = code_of("Prompt")
        self.assertIn("(digest.language || 'en') === 'fr'", prompt)
        claude = node("Claude")["parameters"]["jsonBody"]
        self.assertIn("claude-sonnet-4-20250514", claude)
        self.assertIn("ANTHROPIC_MODEL", claude)

    def test_no_mojibake_or_other_non_ascii_corruption(self):
        raw = (ROOT / "weekly-dev-summary.json").read_text(encoding="utf-8")
        self.assertNotIn("\u9225", raw)  # mojibake for the em dash
        self.assertNotIn("\u922b", raw)  # mojibake for the arrow
        # The only non-ASCII characters the message needs are the em dash and
        # the arrow. Anything else is corruption that slipped through.
        unexpected = {char for char in raw if ord(char) > 127} - {"\u2014", "\u2192"}
        self.assertEqual(unexpected, set())

        fmt = code_of("Format for Slack")
        self.assertIn("\u2014 @", fmt)
        self.assertIn("\u2192", fmt)


class BrokenWorkflowTest(unittest.TestCase):
    def mutate(self):
        return copy.deepcopy(WORKFLOW)

    def test_dangling_connection(self):
        workflow = self.mutate()
        workflow["connections"]["Format for Slack"]["main"][0][0]["node"] = "Ghost"
        problems = vw.validate(workflow)
        self.assertTrue(any("Ghost" in problem for problem in problems))

    def test_duplicate_name(self):
        workflow = self.mutate()
        workflow["nodes"][2]["name"] = workflow["nodes"][1]["name"]
        self.assertTrue(any("duplicate node name" in p for p in vw.validate(workflow)))

    def test_unreachable_node(self):
        workflow = self.mutate()
        workflow["nodes"].append({
            "name": "Orphan", "type": "n8n-nodes-base.noOp", "typeVersion": 1,
            "position": [0, 200], "parameters": {},
        })
        self.assertTrue(any("unreachable" in p for p in vw.validate(workflow)))

    def test_unbalanced_expression(self):
        workflow = self.mutate()
        workflow["nodes"][2]["parameters"]["url"] = "=https://x/{{ $json.repo"
        self.assertTrue(any("unbalanced" in p for p in vw.validate(workflow)))

    def test_empty_code_node(self):
        workflow = self.mutate()
        workflow["nodes"][5]["parameters"]["jsCode"] = "  "
        self.assertTrue(any("empty jsCode" in p for p in vw.validate(workflow)))

    def test_no_trigger(self):
        workflow = self.mutate()
        workflow["nodes"][0]["type"] = "n8n-nodes-base.noOp"
        self.assertTrue(any("no trigger" in p for p in vw.validate(workflow)))


if __name__ == "__main__":
    unittest.main()
