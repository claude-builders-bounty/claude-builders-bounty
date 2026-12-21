#!/usr/bin/env python3
"""Generate a structured CHANGELOG.md from git history.

Zero dependencies (Python 3.8+ stdlib + git). Categorizes commits into
Added / Fixed / Changed / Removed using Conventional Commits prefixes when
present and verb heuristics otherwise, so it works on repos that do not
follow a commit convention.

Usage:
    python3 generate_changelog.py [--repo PATH] [--from TAG] [--to REF]
                                  [--version X.Y.Z] [--update]
                                  [--dry-run] [--include-merges]
                                  [--extra-categories]

Default behavior: collect commits since the last git tag and print an
"Unreleased" section. With --update, prepend that section to CHANGELOG.md
without touching already-released sections (hand-written notes survive).
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

CATEGORIES = ("Added", "Fixed", "Changed", "Removed")

CONVENTIONAL_MAP = {
    "feat": "Added",
    "feature": "Added",
    "add": "Added",
    "fix": "Fixed",
    "bugfix": "Fixed",
    "hotfix": "Fixed",
    "remove": "Removed",
    "revert": "Removed",
    "refactor": "Changed",
    "perf": "Changed",
    "style": "Changed",
    "change": "Changed",
    "update": "Changed",
    "docs": "Changed",
    "doc": "Changed",
    "test": "Changed",
    "tests": "Changed",
    "chore": "Changed",
    "build": "Changed",
    "ci": "Changed",
}

EXTRA_MAP = {
    "docs": "Documentation",
    "doc": "Documentation",
    "perf": "Performance",
    "test": "Testing",
    "tests": "Testing",
    "build": "Build",
    "ci": "CI",
    "chore": "Maintenance",
}

VERB_RULES = (
    ("Removed", re.compile(r"^(remove|drop|delete|deprecate|revert)\b", re.I)),
    ("Fixed", re.compile(r"^(fix|resolve|correct|repair|patch)\b", re.I)),
    ("Added", re.compile(r"^(add|introduce|implement|create|support)\b", re.I)),
    ("Changed", re.compile(r"^(bump|update|upgrade|change|refactor|improve|rename|move|prepare|assert)\b", re.I)),
)

CONVENTIONAL_RE = re.compile(
    r"^(?P<type>[a-zA-Z]+)(?:\([^)]*\))?(?P<bang>!)?:\s*(?P<desc>.+)$"
)


def git(repo: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {result.stderr.strip()}")
    return result.stdout.strip()


def last_tag(repo: Path) -> str | None:
    try:
        tag = git(repo, "describe", "--tags", "--abbrev=0")
    except RuntimeError:
        return None
    return tag or None


def github_base(repo: Path) -> str | None:
    try:
        url = git(repo, "remote", "get-url", "origin")
    except RuntimeError:
        return None
    m = re.match(r"(?:https://github\.com/|git@github\.com:)([^/]+/[^/.]+)(?:\.git)?$", url)
    return f"https://github.com/{m.group(1)}" if m else None


def categorize(subject: str, body: str, extra: bool) -> tuple[str, str, bool]:
    """Return (category, display_text, is_breaking)."""
    breaking = "BREAKING CHANGE" in body or "BREAKING-CHANGE" in body
    m = CONVENTIONAL_RE.match(subject)
    if m:
        ctype = m.group("type").lower()
        breaking = breaking or bool(m.group("bang"))
        desc = m.group("desc").strip()
        if extra and ctype in EXTRA_MAP:
            category = EXTRA_MAP[ctype]
        else:
            category = CONVENTIONAL_MAP.get(ctype, "Changed")
        return category, desc[0].upper() + desc[1:] if desc else subject, breaking
    for category, pattern in VERB_RULES:
        if pattern.match(subject):
            return category, subject, breaking
    return "Changed", subject, breaking


def collect(repo: Path, frm: str | None, to: str, include_merges: bool):
    rng = f"{frm}..{to}" if frm else to
    args = ["log", rng, "--reverse", "--format=%H%x1f%s%x1f%b%x1e"]
    if not include_merges:
        args.append("--no-merges")
    raw = git(repo, *args)
    commits = []
    for chunk in raw.split("\x1e"):
        chunk = chunk.strip("\n")
        if not chunk.strip():
            continue
        parts = chunk.split("\x1f")
        full_hash = parts[0].strip()
        subject = parts[1].strip() if len(parts) > 1 else ""
        body = parts[2] if len(parts) > 2 else ""
        if subject:
            commits.append((full_hash, subject, body))
    return commits


def render_section(
    commits,
    version: str | None,
    extra: bool,
    base_url: str | None,
    link_commits: bool = True,
    release_date: str | None = None,
) -> str:
    grouped: dict[str, list[str]] = {}
    seen: set[str] = set()
    for full_hash, subject, body in commits:
        category, text, breaking = categorize(subject, body, extra)
        key = text.lower()
        if key in seen:  # drop exact-duplicate subjects inside one release
            continue
        seen.add(key)
        entry = f"- {'**BREAKING:** ' if breaking else ''}{text}"
        if base_url and link_commits:
            entry += f" ([{full_hash[:7]}]({base_url}/commit/{full_hash}))"
        grouped.setdefault(category, []).append(entry)

    order = list(CATEGORIES) + (["Documentation", "Performance", "Testing", "Build", "CI", "Maintenance"] if extra else [])
    heading = f"## [{version}] - {release_date or date.today().isoformat()}" if version else "## [Unreleased]"
    lines = [heading, ""]
    if not grouped:
        lines += ["_No changes._", ""]
    for category in order:
        if category in grouped:
            lines += [f"### {category}", "", *grouped[category], ""]
    return "\n".join(lines).rstrip() + "\n"


def update_changelog(path: Path, section: str, base_url: str | None, frm: str | None, version: str | None) -> str:
    header = (
        "# Changelog\n\n"
        "All notable changes to this project will be documented in this file.\n\n"
        "The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).\n\n"
    )
    if not path.exists():
        return header + section
    existing = path.read_text(encoding="utf-8")
    # Replace an existing Unreleased section; keep every released section verbatim.
    pattern = re.compile(r"## \[Unreleased\].*?(?=\n## \[|\Z)", re.S)
    if pattern.search(existing):
        return pattern.sub(section.rstrip() + "\n", existing, count=1)
    # Insert after the header block, before the first release section.
    idx = existing.find("\n## [")
    if idx == -1:
        return existing.rstrip() + "\n\n" + section
    return existing[: idx + 1] + section + "\n" + existing[idx + 1 :]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate CHANGELOG.md from git history.")
    parser.add_argument("--repo", default=".", help="path to the git repository (default: .)")
    parser.add_argument("--from", dest="frm", default=None, help="start ref/tag (default: last git tag)")
    parser.add_argument("--to", default="HEAD", help="end ref (default: HEAD)")
    parser.add_argument("--version", default=None, help="version label for the new section (default: Unreleased)")
    parser.add_argument("--output", default="CHANGELOG.md", help="changelog file (default: CHANGELOG.md)")
    parser.add_argument("--update", action="store_true", help="write into CHANGELOG.md, preserving released sections")
    parser.add_argument("--dry-run", action="store_true", help="print to stdout and write nothing")
    parser.add_argument("--include-merges", action="store_true", help="include merge commits")
    parser.add_argument("--extra-categories", action="store_true", help="split docs/perf/test/build/ci/chore into their own sections")
    parser.add_argument("--no-commit-links", action="store_true", help="do not link entries to commit pages")
    args = parser.parse_args(argv)

    repo = Path(args.repo).resolve()
    try:
        git(repo, "rev-parse", "--git-dir")
    except RuntimeError:
        print(f"error: {repo} is not a git repository", file=sys.stderr)
        return 2

    if args.frm is None:
        # Default range is last-tag..HEAD; a custom --to means full history
        # up to that ref unless --from is given explicitly.
        frm = last_tag(repo) if args.to == "HEAD" else None
    else:
        frm = args.frm or None  # --from "" forces full history
    commits = collect(repo, frm, args.to, args.include_merges)
    base_url = github_base(repo)
    release_date = None
    if args.version and args.to != "HEAD":
        try:
            release_date = git(repo, "log", "-1", "--format=%cs", args.to)
        except RuntimeError:
            release_date = None
    section = render_section(
        commits, args.version, args.extra_categories, base_url,
        link_commits=not args.no_commit_links, release_date=release_date,
    )

    if args.dry_run or not args.update:
        print(section, end="")
        return 0
    out = repo / args.output
    out.write_text(update_changelog(out, section, base_url, frm, args.version), encoding="utf-8")
    print(f"wrote {out} ({len(commits)} commits since {frm or 'repo start'})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
