#!/usr/bin/env python3
"""Generate a structured CHANGELOG.md from a repository's git history.

Scans commits since the last reachable git tag (or full history with --all)
and auto-categorizes them into Added / Changed / Removed / Fixed sections,
emitting a Keep a Changelog formatted CHANGELOG.

Pure Python standard library — no dependencies, works on any OS with git.

Usage:
    python3 generate_changelog.py [--repo PATH] [--since REF] [--all] [-o OUTPUT]

Options:
    --repo PATH    Repository to scan (default: current directory)
    --since REF    Include commits after this ref (default: last reachable tag)
    --all          Include the full history (use when the repo has no tags)
    -o, --output   Write to this file (default: print to stdout)
"""

from __future__ import annotations

import argparse
import datetime as _dt
import re
import subprocess
import sys

# Categories in Keep a Changelog canonical order.
CATEGORIES = ["Added", "Changed", "Removed", "Fixed"]

# English heuristics: first matching rule wins, the rest are Changed.
_CATEGORY_PATTERNS = [
    ("Fixed", (
        r"\bfix(?:es|ed)?\b", r"\bbug", r"\bcrash", r"\bregression",
        r"\bpanic", r"\bhangs?\b", r"\berror\b", r"\bfail(?:s|ure|ed)?\b",
    )),
    ("Removed", (
        r"\bremov(?:e|es|ed|al)\b", r"\bdelet(?:e|es|ed)\b",
        r"\bdrop(?:s|ped)?\b", r"\bdeprecat", r"\bstub\b", r"\bstrip\b",
    )),
    ("Added", (
        r"\badd(?:s|ed)?\b", r"\bnew\b", r"\bintroduc", r"\bimplement",
        r"\bcreate(?:s|d)?\b", r"\bsupport(?:s|ed)?\b", r"\benabl(?:e|ed)\b",
        r"\ballow(?:s|ed)?\b", r"\bprovide(?:s|d)?\b", r"\bexpose\b",
    )),
]
_CATEGORY_RULES = [
    (name, tuple(re.compile(p, re.IGNORECASE) for p in pats))
    for name, pats in _CATEGORY_PATTERNS
]

# conventional-commit prefix, stripped from the displayed entry
_PREFIX_RE = re.compile(
    r"^(?:feat|fix|chore|docs|style|refactor|perf|test|build|ci|revert)"
    r"(?:\([^)]*\))?!?:\s*",
    re.IGNORECASE,
)

# When a subject leads with a conventional-commit type, trust it over keywords.
_PREFIX_CATEGORY = {
    "feat": "Added",
    "fix": "Fixed",
    "chore": "Changed",
    "docs": "Changed",
    "style": "Changed",
    "refactor": "Changed",
    "perf": "Changed",
    "test": "Changed",
    "build": "Changed",
    "ci": "Changed",
    "revert": "Changed",
}


def _git(args: list[str], cwd: str) -> str:
    """Run a git command; return stripped stdout. Raises RuntimeError on failure."""
    result = subprocess.run(
        ["git", *args], cwd=cwd, capture_output=True, text=True,
        encoding="utf-8", errors="replace",
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or f"git {' '.join(args)} failed")
    return result.stdout.strip()


def _rev_parse(rev: str, cwd: str) -> str:
    return _git(["rev-parse", "--verify", f"{rev}^{{commit}}"], cwd)


def classify(subject: str) -> str:
    """Best-guess category for a commit subject line."""
    prefix = _PREFIX_RE.match(subject)
    if prefix:
        kind = re.match(r"^\w+", prefix.group(0).lower()).group(0)
        return _PREFIX_CATEGORY.get(kind, "Changed")
    for name, rules in _CATEGORY_RULES:
        if any(r.search(subject) for r in rules):
            return name
    return "Changed"


def clean_subject(subject: str) -> str:
    """Strip conventional-commit prefix and tidy for display."""
    cleaned = _PREFIX_RE.sub("", subject).strip()
    return cleaned[:1].upper() + cleaned[1:] if cleaned else subject.strip()


def find_base_tag(repo: str) -> str | None:
    """Return the most recent tag reachable from HEAD, or None."""
    try:
        return _git(["describe", "--tags", "--abbrev=0"], repo)
    except RuntimeError:
        return None


def build_changelog(repo: str, since: str | None, use_all: bool) -> tuple[str, str]:
    """Return (changelog_markdown, version_label). Raises RuntimeError on bad input."""
    try:
        _git(["rev-parse", "--verify", "HEAD"], repo)
    except RuntimeError as exc:
        raise RuntimeError(f"{repo} is not a git repository with any commits ({exc})") from exc

    base = None
    note = None
    commit_log = ""
    if not use_all:
        base = since or find_base_tag(repo)
        if base:
            _rev_parse(base, repo)  # fail fast on a bogus ref
        elif since:
            raise RuntimeError(f"--since ref not found: {since}")
        else:
            note = "(no tags found in this repository — generated full history; " \
                   "re-run with --since <ref> once you have tags)"

        if base:
            head = _rev_parse("HEAD", repo)
            base_commit = _rev_parse(base, repo)
            commit_log = _git(
                ["log", f"{base}..HEAD", "--no-merges", "--pretty=format:%h%x09%s"], repo)
            if not commit_log and head == base_commit:
                # HEAD is the tagged release itself: include that commit.
                commit_log = _git(["log", "-1", "--no-merges", "--pretty=format:%h%x09%s", base], repo)
    else:
        note = "(full history; use --since <ref> to scope to a release)"

    if not use_all and not base and since:
        commit_log = _git(["log", since + "..HEAD", "--no-merges", "--pretty=format:%h%x09%s"], repo)

    if not commit_log and base:
        raise RuntimeError(f"no commits found after '{base}' — nothing to document")
    if not commit_log:
        commit_log = _git(["log", "--no-merges", "--pretty=format:%h%x09%s"], repo)

    buckets: dict[str, list[str]] = {cat: [] for cat in CATEGORIES}
    seen: set[str] = set()
    for line in commit_log.splitlines():
        if "\t" not in line:
            continue
        short_sha, subject = line.split("\t", 1)
        cleaned = clean_subject(subject)
        key = cleaned.lower()
        if key in seen or key.startswith("merge "):
            continue
        seen.add(key)
        buckets[classify(subject)].append(f"- {cleaned} ({short_sha})")

    if base and not use_all:
        head_tagged = base == find_base_tag(repo) and _rev_parse("HEAD", repo) == _rev_parse(base, repo)
        version_label = base if head_tagged else "Unreleased"
    else:
        version_label = "Unreleased"

    today = _dt.date.today().isoformat()
    header_warn = f"\n> _Note: {note}_\n" if note else ""
    lines = [
        "# Changelog",
        "",
        "All notable changes to this project will be documented in this file.",
        "",
        "The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),",
        "and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).",
        "",
        f"## [{version_label}] - {today}",
        header_warn.rstrip("\n"),
        "",
    ]
    for cat in CATEGORIES:
        if buckets[cat]:
            lines.append(f"### {cat}")
            lines.extend(buckets[cat])
            lines.append("")
    if not any(buckets.values()):
        lines.append("### Changed")
        lines.append("- _No notable changes detected since the last release._")
        lines.append("")
    return "\n".join(lines).rstrip("\n") + "\n", version_label


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Generate a structured CHANGELOG.md from git history since the last tag.",
    )
    parser.add_argument("--repo", default=".", help="repository to scan (default: current directory)")
    parser.add_argument("--since", help="include commits after this ref (default: last reachable tag)")
    parser.add_argument("--all", action="store_true", help="include the full history")
    parser.add_argument("-o", "--output", help="write to this file (default: print to stdout)")
    args = parser.parse_args(argv)

    try:
        changelog, version_label = build_changelog(args.repo, args.since, args.all)
    except RuntimeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if args.output:
        import os
        os.makedirs(os.path.dirname(os.path.abspath(args.output)) or ".", exist_ok=True)
        with open(args.output, "w", encoding="utf-8") as fh:
            fh.write(changelog)
        print(f"wrote {args.output} ({version_label})")
    else:
        sys.stdout.write(changelog)
    return 0


if __name__ == "__main__":
    sys.exit(main())
