#!/usr/bin/env python3
"""claude-review: generate a structured PR review from a GitHub PR URL."""
import argparse
import json
import re
import subprocess
import sys

RISK_PATTERNS = [
    (r"rm\s+-rf", "destructive shell command"),
    (r"eval\(", "use of eval"),
    (r"exec\(", "use of exec"),
    (r"password|secret|token", "possible secret in code"),
    (r"TODO|FIXME|XXX", "unresolved TODO/FIXME"),
    (r"console\.log", "debug logging left in code"),
    (r"print\(", "debug print left in code"),
]


def fetch_pr(pr_url):
    # parse owner/repo/number
    m = re.search(r"github\.com/([^/]+)/([^/]+)/pull/(\d+)", pr_url)
    if not m:
        raise SystemExit("Invalid PR URL")
    owner, repo, num = m.group(1), m.group(2), m.group(3)
    # metadata
    meta = subprocess.run(
        ["gh", "pr", "view", num, "--repo", f"{owner}/{repo}", "--json",
         "title,body,additions,deletions,changedFiles,author,headRefName"],
        capture_output=True, text=True,
    )
    if meta.returncode != 0:
        raise SystemExit(meta.stderr)
    data = json.loads(meta.stdout)
    # diff
    diff = subprocess.run(
        ["gh", "pr", "diff", num, "--repo", f"{owner}/{repo}"],
        capture_output=True, text=True,
    )
    data["diff"] = diff.stdout
    data["owner"] = owner
    data["repo"] = repo
    data["number"] = num
    return data


def analyze(data):
    diff = data.get("diff", "")
    files = re.findall(r"^diff --git a/(.+) b/", diff, re.MULTILINE)
    added = data.get("additions", 0)
    deleted = data.get("deletions", 0)
    risks = []
    for pat, label in RISK_PATTERNS:
        if re.search(pat, diff, re.IGNORECASE):
            risks.append(label)
    if added > 500:
        risks.append("large change (>500 lines added)")
    if not files:
        risks.append("no file changes detected")

    suggestions = []
    if "README" not in " ".join(files):
        suggestions.append("Consider updating documentation/README.")
    if "test" not in " ".join(f.lower() for f in files):
        suggestions.append("No test files changed; consider adding tests.")
    if len(files) > 10:
        suggestions.append("Large PR (many files); consider splitting.")

    # confidence
    if risks and len(risks) >= 3:
        confidence = "Low"
    elif risks:
        confidence = "Medium"
    else:
        confidence = "High"

    summary = (
        f"PR #{data['number']} '{data['title']}' by {data.get('author',{}).get('login','?')} "
        f"changes {len(files)} file(s) (+{added}/-{deleted})."
    )

    md = []
    md.append(f"# PR Review: {data['title']}")
    md.append("")
    md.append(f"**PR:** https://github.com/{data['owner']}/{data['repo']}/pull/{data['number']}")
    md.append("")
    md.append("## Summary")
    md.append(summary)
    md.append("")
    md.append("## Identified risks")
    if risks:
        for r in risks:
            md.append(f"- {r}")
    else:
        md.append("- None identified.")
    md.append("")
    md.append("## Improvement suggestions")
    if suggestions:
        for s in suggestions:
            md.append(f"- {s}")
    else:
        md.append("- Looks good.")
    md.append("")
    md.append(f"## Confidence score: {confidence}")
    md.append("")
    md.append("## Files changed")
    for f in files:
        md.append(f"- {f}")
    return "\n".join(md)


def main():
    ap = argparse.ArgumentParser(description="Generate a structured PR review")
    ap.add_argument("--pr", required=True, help="PR URL")
    ap.add_argument("--out", help="Output file (default: stdout)")
    args = ap.parse_args()
    data = fetch_pr(args.pr)
    md = analyze(data)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(md + "\n")
        print(f"Written to {args.out}")
    else:
        print(md)


if __name__ == "__main__":
    main()
