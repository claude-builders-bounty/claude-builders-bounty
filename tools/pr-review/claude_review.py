#!/usr/bin/env python3
"""Claude Code PR review agent.

Usage:
    python claude_review.py --pr https://github.com/owner/repo/pull/123
    python claude_review.py --pr https://github.com/owner/repo/pull/123 --out review.md
"""
import argparse
import os
import re
import sys
import urllib.request
import urllib.error
import json

GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")


class ReviewError(Exception):
    pass


def _request(url):
    req = urllib.request.Request(url)
    req.add_header("Accept", "application/vnd.github+json")
    if GITHUB_TOKEN:
        req.add_header("Authorization", f"token {GITHUB_TOKEN}")
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise ReviewError(f"GitHub API error {e.code} for {url}: {e.reason}") from e
    except urllib.error.URLError as e:
        raise ReviewError(f"Network error for {url}: {e.reason}") from e


def parse_pr_url(url):
    m = re.search(r"github\.com/([^/]+/[^/]+)/pull/(\d+)", url)
    if not m:
        raise ValueError(f"not a PR url: {url}")
    return m.group(1), int(m.group(2))


def fetch_pr(repo, number):
    pr = _request(f"https://api.github.com/repos/{repo}/pulls/{number}")
    files = []
    page = 1
    while True:
        batch = _request(f"https://api.github.com/repos/{repo}/pulls/{number}/files?per_page=100&page={page}")
        if not isinstance(batch, list) or not batch:
            break
        files.extend(batch)
        if len(batch) < 100:
            break
        page += 1
    return pr, files


def analyze(pr, files):
    title = pr.get("title", "")
    body = pr.get("body") or ""
    additions = pr.get("additions", 0)
    deletions = pr.get("deletions", 0)
    changed_files = [f.get("filename", "") for f in files]
    total_files = len(changed_files)

    risks = []
    suggestions = []

    # Large PR
    if total_files > 20:
        risks.append(f"Large PR touching {total_files} files; review in smaller chunks if possible.")
    if additions + deletions > 800:
        risks.append(f"Big diff ({additions}+/{deletions}-); higher chance of subtle regressions.")

    # Missing tests
    test_files = [f for f in changed_files if "test" in f.lower()]
    code_files = [f for f in changed_files if f.endswith((".py", ".js", ".ts", ".go", ".rs", ".java")) and "test" not in f.lower()]
    if code_files and not test_files:
        risks.append("Code changed but no test files updated; consider adding tests.")
    else:
        suggestions.append("Tests updated alongside code — good.")

    # Risky patterns in patches
    for f in files:
        patch = f.get("patch") or ""
        if "TODO" in patch or "FIXME" in patch:
            risks.append(f"TODO/FIXME left in {f.get('filename')}.")
        if "console.log" in patch or "debugger;" in patch or "pdb.set_trace" in patch:
            risks.append(f"Debug statement left in {f.get('filename')}.")
        if "test" not in (f.get("filename") or "").lower() and re.search(r"(?i)(password|secret|api_key|token)\s*=\s*['\"]", patch):
            risks.append(f"Possible hardcoded credential in {f.get('filename')}.")

    # Confidence
    if len(risks) >= 4:
        confidence = "Low"
    elif len(risks) >= 2:
        confidence = "Medium"
    else:
        confidence = "High"

    # Summary
    summary = (
        f"This PR ({title}) changes {total_files} file(s) with {additions} additions "
        f"and {deletions} deletions. "
    )
    if body.strip():
        summary += "Description: " + body.strip().split("\n")[0][:200]

    if not risks:
        risks.append("No obvious risks detected by heuristic review.")
    if not suggestions:
        suggestions.append("Consider adding a changelog entry and updating docs.")

    return {
        "title": title,
        "summary": summary,
        "risks": risks,
        "suggestions": suggestions,
        "confidence": confidence,
        "files": changed_files,
    }


def render(result):
    lines = []
    lines.append("# PR Review")
    lines.append("")
    lines.append(f"**Summary:** {result['summary']}")
    lines.append("")
    lines.append("## Risks")
    for r in result["risks"]:
        lines.append(f"- {r}")
    lines.append("")
    lines.append("## Suggestions")
    for s in result["suggestions"]:
        lines.append(f"- {s}")
    lines.append("")
    lines.append(f"**Confidence:** {result['confidence']}")
    lines.append("")
    lines.append("## Files changed")
    for f in result["files"]:
        lines.append(f"- `{f}`")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description="Review a GitHub PR and emit a structured Markdown review.")
    parser.add_argument("--pr", required=True, help="PR URL")
    parser.add_argument("--out", default=None, help="output file (default stdout)")
    args = parser.parse_args()

    try:
        repo, number = parse_pr_url(args.pr)
        pr, files = fetch_pr(repo, number)
    except (ValueError, ReviewError) as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)
    result = analyze(pr, files)
    text = render(result)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(text)
        print(f"Wrote {args.out}")
    else:
        print(text)


if __name__ == "__main__":
    main()
