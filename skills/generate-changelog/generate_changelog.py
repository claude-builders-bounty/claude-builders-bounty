#!/usr/bin/env python3
"""Generate a structured CHANGELOG.md from git history (commits since last tag)."""
import argparse
import re
import subprocess
import sys
from collections import OrderedDict

CATEGORIES = OrderedDict([
    ("Added", re.compile(r"^\s*(add|feat|feature|introduce|new)\b", re.IGNORECASE)),
    ("Fixed", re.compile(r"^\s*(fix|bugfix|hotfix|patch|resolve)\b", re.IGNORECASE)),
    ("Changed", re.compile(r"^\s*(change|update|refactor|improve|modify|bump|upgrade|chore)\b", re.IGNORECASE)),
    ("Removed", re.compile(r"^\s*(remove|delete|drop|deprecate)\b", re.IGNORECASE)),
])


def run_git(args):
    return subprocess.check_output(["git"] + args, text=True, stderr=subprocess.DEVNULL).strip()


def last_tag():
    try:
        return run_git(["describe", "--tags", "--abbrev=0"])
    except subprocess.CalledProcessError:
        return None


def commits_since(tag):
    rng = f"{tag}..HEAD" if tag else "HEAD"
    out = run_git(["log", rng, "--pretty=format:%H%x1f%s%x1f%an"])
    if not out:
        return []
    items = []
    for line in out.splitlines():
        parts = line.split("\x1f")
        if len(parts) < 3:
            continue
        sha, subject, author = parts[0], parts[1], parts[2]
        items.append((sha, subject, author))
    return items


def categorize(subject):
    # Conventional commits: type(scope): msg
    m = re.match(r"^(\w+)(?:\([^)]*\))?!?:\s*(.*)$", subject)
    if m:
        ctype = m.group(1).lower()
        rest = m.group(2)
        mapping = {
            "feat": "Added", "add": "Added",
            "fix": "Fixed", "bugfix": "Fixed",
            "chore": "Changed", "refactor": "Changed", "docs": "Changed",
            "update": "Changed", "improve": "Changed", "perf": "Changed",
            "remove": "Removed", "revert": "Removed",
        }
        cat = mapping.get(ctype)
        if cat:
            return cat, rest or subject
    for cat, rx in CATEGORIES.items():
        if rx.match(subject):
            return cat, subject
    return "Changed", subject


def build(tag):
    commits = commits_since(tag)
    buckets = {k: [] for k in CATEGORIES}
    for sha, subject, author in commits:
        cat, text = categorize(subject)
        buckets.setdefault(cat, []).append((sha, text, author))
    lines = ["# Changelog", ""]
    if tag:
        lines.append(f"## Unreleased (since {tag})")
    else:
        lines.append("## All commits")
    lines.append("")
    for cat in ["Added", "Fixed", "Changed", "Removed"]:
        items = buckets.get(cat, [])
        if not items:
            continue
        lines.append(f"### {cat}")
        lines.append("")
        for sha, text, author in items:
            lines.append(f"- {text} ({sha[:7]})")
        lines.append("")
    if not commits:
        lines.append("_No commits found._")
        lines.append("")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--output", "-o", default="CHANGELOG.md")
    ap.add_argument("--tag", default=None, help="tag to diff from (default: last tag)")
    args = ap.parse_args()
    tag = args.tag if args.tag else last_tag()
    content = build(tag)
    with open(args.output, "w", encoding="utf-8") as fh:
        fh.write(content)
    print(f"Wrote {args.output} ({len(content.splitlines())} lines), base tag: {tag or '(none)'}")


if __name__ == "__main__":
    main()
