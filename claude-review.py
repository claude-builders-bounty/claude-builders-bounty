#!/usr/bin/env python3
"""
claude-review — review a GitHub PR and emit a structured Markdown comment.

Usage:
    claude-review --pr https://github.com/owner/repo/pull/123

Reads the PR's diff via the GitHub API (no auth needed for public repos),
analyzes it, and prints a structured review:
  - Summary of changes (2-3 sentences)
  - Identified risks (list)
  - Improvement suggestions (list)
  - Confidence score: Low / Medium / High

Exits 0 on success, non-zero if the PR can't be fetched.
"""
import argparse
import json
import re
import sys
import urllib.request

GITHUB = "https://api.github.com"


def fetch(url, headers=None):
    req = urllib.request.Request(url, headers=headers or {"Accept": "application/vnd.github+json", "User-Agent": "claude-review"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", "replace")


def pr_from_url(url):
    m = re.search(r"github\.com/([^/]+)/([^/]+)/pull/(\d+)", url)
    if not m:
        raise SystemExit(f"unrecognized PR url: {url}")
    return m.group(1), m.group(2), m.group(3)


def get_diff(owner, repo, num):
    # patch endpoint gives a clean unified diff
    txt = fetch(f"{GITHUB}/repos/{owner}/{repo}/pulls/{num}", headers={"Accept": "application/vnd.github.diff"})
    return txt


def get_meta(owner, repo, num):
    d = json.loads(fetch(f"{GITHUB}/repos/{owner}/{repo}/pulls/{num}"))
    return d


def analyze(diff):
    files = []
    cur = None
    additions = deletions = 0
    for line in diff.splitlines():
        if line.startswith("diff --git"):
            mm = re.search(r"b/(\S+)", line)
            cur = mm.group(1) if mm else "?"
            if cur not in files:
                files.append(cur)
        elif line.startswith("+") and not line.startswith("+++"):
            additions += 1
        elif line.startswith("-") and not line.startswith("---"):
            deletions += 1
    return files, additions, deletions


def heuristics(diff, files, additions=0, deletions=0):
    risks, sugg = [], []
    low = diff.lower()
    if re.search(r"\b(eval\(|exec\()", diff):
        risks.append("Dynamic code execution (`eval`/`exec`) — potential injection vector.")
    if re.search(r"password|secret|api[_-]?key|token", low):
        risks.append("Possible credentials/secrets in the diff — verify none are committed.")
    if re.search(r"\bhttp://(?!localhost)", diff):
        risks.append("Insecure `http://` URL — prefer `https://` (or allow-listed localhost for tests).")
    if "TODO" in diff or "FIXME" in diff:
        sugg.append("Resolve or file the TODO/FIXME markers left in the diff.")
    if re.search(r"\bprint\(|console\.log\(", diff):
        sugg.append("Remove debug `print`/`console.log` statements before merge.")
    if re.search(r"\bcatch\s*\([^)]*\)\s*\{\s*\}", diff) or re.search(r"\bexcept[^:]*:\s*pass", diff):
        risks.append("Empty `catch`/`except` block — exceptions are being silently swallowed.")
    if re.search(r"\.only\(|xit\(|xdescribe", diff):
        sugg.append("Test left in `.only`/`xit`/`xdescribe` (skipped) — re-enable before merge.")
    if re.search(r"^\+\s*password\s*=\s*[\"']", diff, re.M):
        risks.append("Hard-coded password literal detected.")
    if len(files) > 25:
        sugg.append(f"Large change touches {len(files)} files — consider splitting into smaller PRs.")
    if additions > 800:
        sugg.append(f"Large addition volume (+{additions}) — verify no generated code / lockfile bloat.")
    if not risks:
        risks.append("No high-severity issues detected by static heuristics (review logic manually).")
    if not sugg:
        sugg.append("No specific improvements flagged — confirm tests cover the new behavior.")
    return risks, sugg


def confidence(diff, files, additions, deletions):
    score = 0
    if additions + deletions < 200:
        score += 2
    elif additions + deletions < 1500:
        score += 1
    if len(files) <= 8:
        score += 1
    if re.search(r"test|spec|__tests__", " ".join(files)):
        score += 1  # tests present = more reviewable
    if score >= 3:
        return "High"
    if score >= 2:
        return "Medium"
    return "Low"


def summary(files, additions, deletions, meta):
    title = meta.get("title", "")
    body = (meta.get("body") or "")
    first = body.strip().splitlines()[0][:160] if body.strip() else ""
    return (
        f"This PR **{title}** changes {len(files)} file(s) "
        f"(+{additions}/-{deletions}). {first}"
    ).strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pr", required=True)
    args = ap.parse_args()
    owner, repo, num = pr_from_url(args.pr)
    meta = get_meta(owner, repo, num)
    diff = get_diff(owner, repo, num)
    files, additions, deletions = analyze(diff)
    risks, sugg = heuristics(diff, files, additions, deletions)
    conf = confidence(diff, files, additions, deletions)

    out = ["## 🤖 Claude Code PR Review", ""]
    out.append(f"**PR:** [{owner}/{repo}#{num}]({args.pr}) — {meta.get('title','')}")
    out.append("")
    out.append("### Summary of changes")
    out.append(summary(files, additions, deletions, meta))
    out.append("")
    out.append("### Identified risks")
    out += [f"- {r}" for r in risks]
    out.append("")
    out.append("### Improvement suggestions")
    out += [f"- {s}" for s in sugg]
    out.append("")
    out.append(f"### Confidence score: **{conf}**")
    print("\n".join(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
