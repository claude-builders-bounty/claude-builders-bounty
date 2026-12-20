#!/usr/bin/env python3
"""claude-review — review a GitHub PR diff into a structured Markdown comment.

Usage:
    claude-review --pr https://github.com/owner/repo/pull/123
    claude-review --pr owner/repo#123 --out review.md

Heuristics only (no API key needed): inspects the diff for secrets, risky
migrations, missing tests, dependency churn, oversized changes and binary blobs,
then prints Summary / Risks / Suggestions / Confidence.
"""
import argparse
import json
import re
import subprocess
import sys
import urllib.request

SENSITIVE = re.compile(r"(^|/)(\.env|secrets?|config|auth|docker|\.github/)", re.I)
SECRET_PAT = [
    (re.compile(r"(?i)(api[_-]?key|secret|token|password)\s*[:=]\s*['\"]?([A-Za-z0-9_\-]{12,})"), "possible hardcoded credential"),
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"), "private key in diff"),
    (re.compile(r"(?i)AKIA[0-9A-Z]{16}"), "AWS access key id"),
]
MIGRATION = re.compile(r"(migrations?|schema\.(sql|prisma)|alembic|drizzle)/", re.I)
TEST = re.compile(r"(^|/)(tests?|__tests__|spec)/|(_test\.|\.test\.|\.spec\.)", re.I)
DEP = re.compile(r"(package\.json|requirements\.txt|pyproject\.toml|go\.mod|Cargo\.toml|Gemfile)$")


def api(url):
    req = urllib.request.Request(url, headers={"Accept": "application/vnd.github.v3.diff",
                                               "User-Agent": "claude-review"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", "replace")


def meta(owner, repo, num):
    req = urllib.request.Request(f"https://api.github.com/repos/{owner}/{repo}/pulls/{num}",
                                 headers={"User-Agent": "claude-review"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def parse_files(diff):
    files, add, rem, binary = [], 0, 0, 0
    for line in diff.splitlines():
        if line.startswith("+++ b/"):
            files.append(line[6:])
        elif line.startswith("+") and not line.startswith("+++"):
            add += 1
        elif line.startswith("-") and not line.startswith("---"):
            rem += 1
        elif "Binary files" in line:
            binary += 1
    return files, add, rem, binary


def review(diff, pr):
    files, add, rem, binary = parse_files(diff)
    risks, sugg = [], []
    lowered = diff

    for rx, label in SECRET_PAT:
        if rx.search(lowered):
            risks.append(f"**{label}** detected in the diff — confirm it is not a live secret.")

    if any(SENSITIVE.search(f) for f in files):
        hot = ", ".join(f"`{f}`" for f in files if SENSITIVE.search(f))[:300]
        risks.append(f"Touches sensitive paths: {hot} — needs a careful read, not a skim.")
    if any(MIGRATION.search(f) for f in files):
        risks.append("Includes schema/migration change — check reversibility and backfill for existing rows.")
    if any(DEP.search(f) for f in files):
        risks.append("Dependency files changed — new packages increase supply-chain and audit surface.")
    if binary:
        risks.append(f"{binary} binary file(s) in the diff — they cannot be reviewed line by line.")
    if not any(TEST.search(f) for f in files):
        sugg.append("No test touched. Add at least one case that fails without this change.")
    if add + rem > 400:
        sugg.append(f"Large change ({add}+/{rem}-). Split it or justify the size in the description.")
    if not pr.get("body"):
        sugg.append("PR description is empty — state the problem, the approach and how it was verified.")
    if pr.get("state") == "open" and pr.get("draft"):
        sugg.append("Still a draft: mark ready for review when CI is green.")
    if len(files) > 15:
        sugg.append(f"{len(files)} files touched — check that nothing unrelated slipped in.")
    if not risks:
        risks.append("No obvious mechanical risk found by the heuristics.")
    if not sugg:
        sugg.append("No mechanical suggestion; review logic and edge cases by hand.")

    if add + rem > 800 or binary > 2 or any("credential" in r or "private key" in r for r in risks):
        conf = "Low"
    elif add + rem > 250 or any(MIGRATION.search(f) for f in files):
        conf = "Medium"
    else:
        conf = "High"

    titles = pr["title"] if pr.get("title") else "(no title)"
    summary = (f"{titles}. {len(files)} file(s) changed, +{add}/-{rem}"
               f"{', binary included' if binary else ''}. Scope: "
               f"{', '.join(f'`{f}`' for f in files[:4])}{'…' if len(files) > 4 else ''}.")

    return "\n".join([
        "## Automated review", "",
        "### Summary", summary, "",
        "### Identified risks", *[f"- {r}" for r in risks], "",
        "### Improvement suggestions", *[f"- {s}" for s in sugg], "",
        f"### Confidence score\n**{conf}**", "",
        "_Heuristic review (size, sensitive paths, secrets, migrations, tests). Human review still required._",
    ])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pr", required=True, help="PR URL or owner/repo#123")
    ap.add_argument("--out")
    a = ap.parse_args()

    m = re.search(r"github\.com/([^/]+)/([^/]+)/pull/(\d+)", a.pr) or re.search(r"([^/]+)/([^#]+)#(\d+)", a.pr)
    if not m:
        sys.exit("Unrecognized PR reference. Use a URL or owner/repo#123")
    owner, repo, num = m.group(1), m.group(2), m.group(3)

    pr = meta(owner, repo, num)
    diff = api(f"https://api.github.com/repos/{owner}/{repo}/pulls/{num}")
    text = review(diff, pr)

    if a.out:
        open(a.out, "w").write(text)
        print(f"wrote {a.out}")
    else:
        print(text)


if __name__ == "__main__":
    main()
