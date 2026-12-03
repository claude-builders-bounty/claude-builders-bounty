"""claude-review: AI-powered pull request reviewer.

Fetches a GitHub pull request diff and asks Claude to produce a structured
Markdown review: summary, risks, improvement suggestions, and a confidence
score.

Usage:
    python -m claude_review --pr https://github.com/owner/repo/pull/123
    claude-review --pr <url> --format json --out review.md

Environment:
    GITHUB_TOKEN      GitHub token (optional for public repos, raises rate limits)
    ANTHROPIC_API_KEY Anthropic API key (required)
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Optional

GITHUB_API = "https://api.github.com"
ANTHROPIC_API = "https://api.anthropic.com/v1/messages"
DEFAULT_MODEL = "claude-sonnet-4-20250514"
MAX_DIFF_CHARS = 120_000
API_VERSION = "2023-06-01"

PR_URL_RE = re.compile(
    r"^https?://github\.com/(?P<owner>[^/]+)/(?P<repo>[^/]+)/pull/(?P<number>\d+)"
)

REVIEW_PROMPT = """You are an expert code reviewer. Review the following pull request
diff and respond with ONLY a Markdown review in exactly this structure:

## Summary
<2-3 sentences describing what the PR changes and why>

## Identified Risks
- <risk 1>
- <risk 2>
...

## Improvement Suggestions
- <suggestion 1>
- <suggestion 2>
...

## Confidence
<Low | Medium | High> — <one sentence justifying the score>

Rules:
- Be specific: reference file names, function names, and line-level concerns.
- If a section has nothing to report, write "- None identified".
- Do not invent issues; only report what the diff supports.
- Output Markdown only — no preamble, no code fences around the whole review.

---
Pull Request: {title}
Author: {author}
Base: {base} <- Head: {head}
{additions} additions, {deletions} deletions across {changed_files} files.

```diff
{diff}
```
"""


@dataclass
class PullRequest:
    owner: str
    repo: str
    number: int
    title: str
    author: str
    base: str
    head: str
    additions: int
    deletions: int
    changed_files: int
    diff: str


def parse_pr_url(url: str):
    m = PR_URL_RE.match(url.strip())
    if not m:
        raise ValueError(
            f"Not a GitHub pull request URL: {url!r}. "
            "Expected https://github.com/owner/repo/pull/123"
        )
    return m.group("owner"), m.group("repo"), int(m.group("number"))


def _request(url: str, headers: dict, data: Optional[bytes] = None) -> bytes:
    req = urllib.request.Request(
        url, data=data, headers=headers, method="POST" if data else "GET"
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return resp.read()
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")[:500]
        raise RuntimeError(f"HTTP {e.code} from {url}: {body}") from e


def github_headers() -> dict:
    headers = {
        "Accept": "application/vnd.github.v3.diff",
        "User-Agent": "claude-review",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def fetch_pull_request(url: str) -> PullRequest:
    owner, repo, number = parse_pr_url(url)
    api_headers = {**github_headers(), "Accept": "application/vnd.github+json"}

    meta = json.loads(
        _request(f"{GITHUB_API}/repos/{owner}/{repo}/pulls/{number}", api_headers)
    )
    diff = _request(
        f"{GITHUB_API}/repos/{owner}/{repo}/pulls/{number}",
        github_headers(),
    ).decode("utf-8", "replace")

    if len(diff) > MAX_DIFF_CHARS:
        diff = (
            diff[:MAX_DIFF_CHARS]
            + "\n\n[... diff truncated for size; review covers the first "
            + f"{MAX_DIFF_CHARS} characters ...]"
        )

    return PullRequest(
        owner=owner,
        repo=repo,
        number=number,
        title=meta.get("title", ""),
        author=(meta.get("user") or {}).get("login", "unknown"),
        base=(meta.get("base") or {}).get("ref", "?"),
        head=(meta.get("head") or {}).get("ref", "?"),
        additions=meta.get("additions", 0),
        deletions=meta.get("deletions", 0),
        changed_files=meta.get("changed_files", 0),
        diff=diff,
    )


def review_with_claude(pr: PullRequest, model: str, api_key: str) -> str:
    prompt = REVIEW_PROMPT.format(
        title=pr.title,
        author=pr.author,
        base=pr.base,
        head=pr.head,
        additions=pr.additions,
        deletions=pr.deletions,
        changed_files=pr.changed_files,
        diff=pr.diff or "(empty diff — possibly a binary-only or docs PR)",
    )
    payload = {
        "model": model,
        "max_tokens": 2000,
        "messages": [{"role": "user", "content": prompt}],
    }
    body = json.dumps(payload).encode()
    resp = json.loads(
        _request(
            ANTHROPIC_API,
            {
                "content-type": "application/json",
                "x-api-key": api_key,
                "anthropic-version": API_VERSION,
            },
            data=body,
        )
    )
    return "".join(block.get("text", "") for block in resp.get("content", []))


def format_report(pr_url: str, pr: PullRequest, review: str) -> str:
    return (
        f"<!-- claude-review: {pr_url} -->\n"
        f"> **PR**: {pr.owner}/{pr.repo}#{pr.number} — {pr.title}\n"
        f"> **Author**: @{pr.author}\n\n"
        f"{review.strip()}\n"
    )


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="claude-review",
        description="Review a GitHub pull request with Claude and emit structured Markdown.",
    )
    parser.add_argument("--pr", required=True, help="Pull request URL")
    parser.add_argument("--format", choices=["markdown", "json"], default="markdown")
    parser.add_argument("--out", help="Write output to file instead of stdout")
    parser.add_argument("--model", default=DEFAULT_MODEL, help="Anthropic model id")
    args = parser.parse_args(argv)

    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        print("error: ANTHROPIC_API_KEY is not set", file=sys.stderr)
        return 2

    pr = fetch_pull_request(args.pr)
    review = review_with_claude(pr, args.model, api_key)
    report = format_report(args.pr, pr, review)

    if args.format == "json":
        output = json.dumps(
            {
                "pr": args.pr,
                "title": pr.title,
                "author": pr.author,
                "review": review.strip(),
                "report": report,
            },
            indent=2,
        )
    else:
        output = report

    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(output + "\n")
        print(f"wrote {args.out}", file=sys.stderr)
    else:
        print(output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
