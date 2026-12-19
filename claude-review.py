#!/usr/bin/env python3
"""
claude-review — Claude Code PR Review Agent

Analyzes a GitHub PR diff and returns a structured Markdown review comment with:
  - Summary of changes (2-3 sentences)
  - Identified risks (list)
  - Improvement suggestions (list)
  - Confidence score: Low / Medium / High

Usage:
    claude-review --pr https://github.com/owner/repo/pull/123
    claude-review --pr owner/repo#123
    claude-review --pr owner/repo/pull/123

Environment variables:
    GITHUB_TOKEN  — GitHub personal access token (required for API access)
    ANTHROPIC_API_KEY — Anthropic API key for AI-powered analysis (optional;
                        falls back to heuristic analysis if not set)

Works as both a CLI tool and a GitHub Action.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.request
import urllib.error
from dataclasses import dataclass
from typing import Optional


@dataclass
class PRInfo:
    owner: str
    repo: str
    number: int
    title: str
    body: str
    diff_url: str
    html_url: str


def parse_pr_ref(ref: str) -> tuple[str, str, int]:
    """Parse a PR reference into (owner, repo, number).

    Accepts:
        https://github.com/owner/repo/pull/123
        https://github.com/owner/repo/pull/123/
        owner/repo#123
        owner/repo/pull/123
    """
    ref = ref.strip()

    # Full URL
    m = re.match(r"https?://github\.com/([^/]+)/([^/]+)/pull/(\d+)", ref)
    if m:
        return m.group(1), m.group(2), int(m.group(3))

    # owner/repo#123
    m = re.match(r"([^/]+)/([^/]+)#(\d+)", ref)
    if m:
        return m.group(1), m.group(2), int(m.group(3))

    # owner/repo/pull/123
    m = re.match(r"([^/]+)/([^/]+)/pull/(\d+)", ref)
    if m:
        return m.group(1), m.group(2), int(m.group(3))

    raise ValueError(
        f"Cannot parse PR reference: {ref}\n"
        "Expected formats:\n"
        "  https://github.com/owner/repo/pull/123\n"
        "  owner/repo#123\n"
        "  owner/repo/pull/123"
    )


def fetch_json(url: str, token: Optional[str] = None) -> dict:
    """Fetch JSON from a URL, with optional GitHub token auth."""
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "claude-review/1.0"}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        print(f"GitHub API error: {e.code} {e.reason}", file=sys.stderr)
        if e.code == 403:
            print("Rate limited or unauthorized. Set GITHUB_TOKEN.", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"Request failed: {e}", file=sys.stderr)
        sys.exit(1)


def fetch_pr(owner: str, repo: str, number: int, token: Optional[str] = None) -> PRInfo:
    """Fetch PR metadata from GitHub API."""
    url = f"https://api.github.com/repos/{owner}/{repo}/pulls/{number}"
    data = fetch_json(url, token)
    return PRInfo(
        owner=owner,
        repo=repo,
        number=number,
        title=data.get("title", ""),
        body=data.get("body") or "",
        diff_url=data.get("diff_url", ""),
        html_url=data.get("html_url", ""),
    )


def fetch_diff(diff_url: str, token: Optional[str] = None) -> str:
    """Fetch the raw diff text from GitHub."""
    headers = {"Accept": "application/vnd.github.v3.diff", "User-Agent": "claude-review/1.0"}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    req = urllib.request.Request(diff_url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        print(f"GitHub API error fetching diff: {e.code} {e.reason}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"Failed to fetch diff: {e}", file=sys.stderr)
        sys.exit(1)


def analyze_diff_heuristic(diff_text: str, pr_info: PRInfo) -> str:
    """Analyze a diff without AI — uses heuristics to produce structured output."""
    files_changed = []
    additions = 0
    deletions = 0

    current_file = None
    for line in diff_text.splitlines():
        if line.startswith("diff --git"):
            m = re.search(r" b/(.+)$", line)
            if m:
                current_file = m.group(1)
                files_changed.append(current_file)
        elif line.startswith("+++ ") or line.startswith("--- "):
            continue
        elif line.startswith("+") and not line.startswith("+++"):
            additions += 1
        elif line.startswith("-") and not line.startswith("---"):
            deletions += 1

    # Build summary
    file_count = len(files_changed)
    net_change = additions - deletions
    change_direction = "adds" if net_change >= 0 else "removes"
    abs_change = abs(net_change)

    summary_lines = [
        f"This PR modifies {file_count} file{'s' if file_count != 1 else ''} "
        f"with {additions} additions and {deletions} deletions "
        f"(net {change_direction} {abs_change} line{'s' if abs_change != 1 else ''}).",
        f"The changes span {', '.join(files_changed[:3])}"
        + (f" and {file_count - 3} more" if file_count > 3 else "")
        + ".",
        "Review the diff carefully before merging, especially any changes to "
        "configuration, authentication, or database files.",
    ]
    summary = " ".join(summary_lines)

    # Identify risks
    risks = []
    diff_lower = diff_text.lower()
    if "rm -rf" in diff_lower or "drop table" in diff_lower or "delete from" in diff_lower:
        risks.append("Destructive operations detected (rm -rf, DROP TABLE, DELETE FROM). "
                     "Verify these are intentional.")
    if "secrets" in diff_lower or ".env" in diff_lower or "api_key" in diff_lower:
        risks.append("Potential secrets or configuration files modified. "
                     "Ensure no credentials are committed.")
    if "chmod" in diff_lower or "777" in diff_lower:
        risks.append("Permission changes detected (chmod). Verify permissions are appropriate.")
    if "eval(" in diff_lower or "exec(" in diff_lower:
        risks.append("Dynamic code execution (eval/exec) detected. Security risk.")
    if any(f.endswith((".yml", ".yaml")) for f in files_changed):
        risks.append("CI/CD configuration changed. Verify workflow changes don't introduce "
                     "unintended behavior.")
    if not risks:
        risks.append("No high-risk patterns detected in the diff.")

    # Improvement suggestions
    suggestions = []
    if additions > 100:
        suggestions.append("Large number of additions ({additions}). Consider breaking into "
                           "smaller, focused PRs for easier review.".format(additions=additions))
    if deletions > 50:
        suggestions.append("Significant deletions ({deletions}). Ensure removed code is "
                           "no longer needed.".format(deletions=deletions))
    if any("test" in f.lower() for f in files_changed):
        suggestions.append("Test files modified. Verify all tests pass and coverage is maintained.")
    if any(f.endswith((".json", ".yaml", ".yml", ".toml", ".ini", ".cfg")) for f in files_changed):
        suggestions.append("Configuration files changed. Validate syntax and expected values.")
    if "console.log" in diff_lower or "print(" in diff_lower:
        suggestions.append("Debug output (console.log/print) detected. Consider removing before merge.")
    if not suggestions:
        suggestions.append("No specific improvements suggested. Code looks reasonable.")

    # Confidence score
    confidence = "High"
    if additions > 200 or deletions > 100:
        confidence = "Medium"
    if additions > 500 or deletions > 300 or "rm -rf" in diff_lower:
        confidence = "Low"

    # Build output
    lines = []
    lines.append(f"## PR Review: #{pr_info.number} — {pr_info.title}")
    lines.append(f"**Repository:** {pr_info.owner}/{pr_info.repo}")
    lines.append(f"**PR Link:** {pr_info.html_url}")
    lines.append("")

    lines.append("### Summary")
    lines.append(summary)
    lines.append("")

    lines.append("### Identified Risks")
    for risk in risks:
        lines.append(f"- {risk}")
    lines.append("")

    lines.append("### Improvement Suggestions")
    for suggestion in suggestions:
        lines.append(f"- {suggestion}")
    lines.append("")

    lines.append(f"### Confidence Score: **{confidence}**")
    lines.append("")
    lines.append("---")
    lines.append("*Review generated by claude-review — automated PR review agent*")

    return "\n".join(lines)


def analyze_with_ai(diff_text: str, pr_info: PRInfo, api_key: str) -> str:
    """Analyze a diff using Anthropic's Claude API."""
    import urllib.parse

    prompt = f"""You are an expert code reviewer. Analyze the following GitHub PR diff and
return a structured Markdown review with exactly these sections:

## Summary
2-3 sentences describing what this PR changes.

## Identified Risks
A bulleted list of risks, security concerns, or potential issues found in the diff.
If no risks, write "No high-risk patterns detected."

## Improvement Suggestions
A bulleted list of concrete, actionable suggestions for improvement.
If none, write "No specific improvements suggested."

## Confidence Score
One of: Low, Medium, or High.

PR Title: {pr_info.title}
Repository: {pr_info.owner}/{pr_info.repo}

Diff:
{diff_text[:12000]}

Return ONLY the Markdown review, nothing else."""

    url = "https://api.anthropic.com/v1/messages"
    payload = {
        "model": "claude-3-haiku-20240307",
        "max_tokens": 1500,
        "messages": [
            {"role": "user", "content": prompt}
        ]
    }

    headers = {
        "Content-Type": "application/json",
        "x-api-key": api_key,
        "anthropic-version": "2023-06-01",
        "User-Agent": "claude-review/1.0",
    }

    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        print(f"Anthropic API error: {e.code} {e.reason}", file=sys.stderr)
        print("Falling back to heuristic analysis.", file=sys.stderr)
        return analyze_diff_heuristic(diff_text, pr_info)
    except Exception as e:
        print(f"Anthropic request failed: {e}", file=sys.stderr)
        print("Falling back to heuristic analysis.", file=sys.stderr)
        return analyze_diff_heuristic(diff_text, pr_info)

    content = data.get("content", [])
    if content and isinstance(content, list):
        return content[0].get("text", analyze_diff_heuristic(diff_text, pr_info))
    return analyze_diff_heuristic(diff_text, pr_info)


def analyze(diff_text: str, pr_info: PRInfo, api_key: Optional[str] = None) -> str:
    """Run analysis — AI if API key available, otherwise heuristic."""
    if api_key:
        return analyze_with_ai(diff_text, pr_info, api_key)
    return analyze_diff_heuristic(diff_text, pr_info)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Claude Code PR Review Agent — structured Markdown PR reviews"
    )
    parser.add_argument(
        "--pr", required=True,
        help="PR URL or reference (e.g., https://github.com/owner/repo/pull/123 or owner/repo#123)",
    )
    parser.add_argument(
        "--token", default=os.environ.get("GITHUB_TOKEN"),
        help="GitHub personal access token (or set GITHUB_TOKEN env var)",
    )
    parser.add_argument(
        "--api-key", default=os.environ.get("ANTHROPIC_API_KEY"),
        help="Anthropic API key for AI-powered analysis (or set ANTHROPIC_API_KEY env var)",
    )
    parser.add_argument(
        "--output", "-o", default=None,
        help="Write review to file instead of stdout",
    )
    args = parser.parse_args()

    try:
        owner, repo, number = parse_pr_ref(args.pr)
    except ValueError as e:
        print(str(e), file=sys.stderr)
        return 1

    if not args.token:
        print("Error: GitHub token required. Set GITHUB_TOKEN or pass --token.", file=sys.stderr)
        return 1

    print(f"Fetching PR #{number} from {owner}/{repo}...", file=sys.stderr)
    pr_info = fetch_pr(owner, repo, number, args.token)

    print(f"Fetching diff...", file=sys.stderr)
    diff_text = fetch_diff(pr_info.diff_url, args.token)

    print(f"Analyzing diff ({len(diff_text)} chars)...", file=sys.stderr)
    review = analyze(diff_text, pr_info, args.api_key)

    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(review)
        print(f"Review written to {args.output}", file=sys.stderr)
    else:
        print(review)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())