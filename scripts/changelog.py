#!/usr/bin/env python3
"""Generate a Keep a Changelog style CHANGELOG.md from git history.

Standard library only. Reads `git log` from a repository and renders a
structured changelog. It never invents entries: every line maps to a real
commit subject + short SHA. No commits, no network, no push.

Usage:
    python3 scripts/changelog.py [REPO] [--since TAG] [--out FILE]
                                 [--title TITLE] [--check FILE]

Exit codes: 0 ok, 1 error (not a git repo, git failed, invalid changelog).
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys

SECTIONS = ["Added", "Changed", "Deprecated", "Removed", "Fixed", "Security"]

ADDED_TYPES = {"feat", "add", "feature"}
FIXED_TYPES = {"fix", "bugfix", "fixes", "bug"}
CHANGED_TYPES = {
    "refactor", "perf", "change", "chore", "docs", "style", "test",
    "build", "ci", "revert", "update",
}
REMOVED_TYPES = {"remove", "removed", "revert", "delete", "deprecate", "deprecated"}
SECURITY_TYPES = {"security", "cve", "vulnerability"}

CONVENTIONAL = re.compile(
    r"^(?P<type>[A-Za-z]+)(?:\((?P<scope>[^)]*)\))?(?P<bang>!)?:\s*(?P<desc>.*)$"
)
BREAKING_BODY = re.compile(r"BREAKING[ -]CHANGE", re.I)

HEADER = """# {title}

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).
"""


class ChangelogError(Exception):
    """Raised when a changelog cannot be produced or validated."""


def run_git(args, cwd):
    """Run a git command, returning stdout; raise ChangelogError on failure."""
    try:
        proc = subprocess.run(
            ["git"] + args, cwd=cwd, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=120,
        )
    except (OSError, subprocess.SubprocessError) as exc:  # pragma: no cover
        raise ChangelogError(f"git failed: {exc}") from exc
    if proc.returncode != 0:
        raise ChangelogError(f"git {' '.join(args)} failed: {proc.stderr.strip()}")
    return proc.stdout


def is_git_repo(path):
    """Return True if `path` is inside a git work tree."""
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--is-inside-work-tree"], cwd=path,
            capture_output=True, text=True, timeout=30,
        )
    except (OSError, subprocess.SubprocessError):  # pragma: no cover
        return False
    return out.returncode == 0 and out.stdout.strip() == "true"


def read_commits(repo, since=None):
    """Return a list of commits (skipping merge commits) newest-first.

    Each commit is a dict: subject, body, sha, author, date, breaking.
    """
    fmt = "%H%x1f%s%x1f%b%x1f%an%x1f%ad"
    args = ["log", f"--pretty=format:{fmt}%x1e", "--date=short", "--no-merges"]
    if since:
        args.append(f"{since}..HEAD")
    raw = run_git(args, repo)
    commits = []
    for chunk in raw.split("\x1e"):
        chunk = chunk.strip("\n").strip()
        if not chunk:
            continue
        parts = chunk.split("\x1f")
        if len(parts) < 4:
            continue
        full, subject, body, author = parts[0], parts[1], parts[2], parts[3]
        date = parts[4] if len(parts) > 4 else ""
        breaking = bool(re.search(r"(?<!\w)!", subject)) or bool(BREAKING_BODY.search(body))
        commits.append({
            "sha": full.strip()[:7], "subject": subject.strip(),
            "body": body.strip(), "author": author.strip(), "date": date.strip(),
            "breaking": breaking,
        })
    return commits


def strip_prefix(subject):
    """Remove a conventional-commit prefix, returning (type, desc, scope)."""
    m = CONVENTIONAL.match(subject.strip())
    if not m:
        return None, subject.strip(), None
    ctype = m.group("type").lower()
    desc = m.group("desc").strip() or subject.strip()
    return ctype, desc, m.group("scope")


def classify(commit):
    """Return the Keep a Changelog section name for a commit."""
    ctype, desc, _ = strip_prefix(commit["subject"])
    hay = (commit["subject"] + " " + commit.get("body", "")).lower()
    if ctype in SECURITY_TYPES or "cve-" in hay or "security" in hay and ctype == "fix":
        return "Security"
    if commit.get("breaking"):
        return "Changed"
    if ctype in ADDED_TYPES:
        return "Added"
    if ctype in FIXED_TYPES:
        return "Fixed"
    if ctype in {"deprecate", "deprecated"}:
        return "Deprecated"
    if ctype in REMOVED_TYPES:
        return "Removed"
    if ctype in CHANGED_TYPES or ctype is None:
        return "Changed"
    return "Changed"


def render_entry(commit):
    """Render one changelog bullet from a commit, prefixed with BREAKING if so."""
    _, desc, _ = strip_prefix(commit["subject"])
    text = desc if desc else commit["subject"].strip()
    text = re.sub(r"\s+", " ", text).strip()
    badge = "**BREAKING** " if commit.get("breaking") else ""
    sha = commit.get("sha", "").strip()
    tail = f" (`{sha}`)" if sha else ""
    return f"- {badge}{text}{tail}"


def render_changelog(commits, title="Changelog", version="Unreleased", date=None):
    """Render commits to a full Keep a Changelog document string."""
    buckets = {name: [] for name in SECTIONS}
    for c in commits:
        buckets.setdefault(classify(c), []).append(render_entry(c))
    lines = [HEADER.format(title=title).rstrip(), ""]
    heading = f"## [{version}]"
    if date:
        heading += f" - {date}"
    lines.append(heading)
    lines.append("")
    any_entries = False
    for name in SECTIONS:
        items = buckets.get(name) or []
        if not items:
            continue
        any_entries = True
        lines.append(f"### {name}")
        lines.append("")
        lines.extend(items)
        lines.append("")
    if not any_entries:
        lines.append("<!-- no changes in this range -->")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def generate(repo, since=None, title="Changelog", version="Unreleased"):
    """Generate a changelog document for a repo path."""
    repo = os.path.abspath(repo)
    if not is_git_repo(repo):
        raise ChangelogError(f"not a git repository: {repo}")
    commits = read_commits(repo, since=since)
    return render_changelog(commits, title=title, version=version)


def check_changelog(path):
    """Validate an existing changelog file. Returns a list of problems."""
    problems = []
    if not os.path.exists(path):
        return [f"file not found: {path}"]
    text = open(path, encoding="utf-8", errors="replace").read()
    if not text.strip():
        problems.append("empty file")
        return problems
    if not re.search(r"(?m)^#\s+\S", text):
        problems.append("missing top-level '# ' title")
    if "keepachangelog" not in text.lower() and "keep a changelog" not in text.lower():
        problems.append("missing Keep a Changelog reference")
    sections = re.findall(r"(?m)^###\s+(.+?)\s*$", text)
    for s in sections:
        if s not in SECTIONS:
            problems.append(f"unknown section: {s!r} (allowed: {', '.join(SECTIONS)})")
    if re.search(r"(?m)^###\s+\S[^\n]*\n\s*(?=\n###|\n##|\Z)", text):
        problems.append("empty section found")
    # sections must not be duplicated under one release
    releases = re.split(r"(?m)^##\s+", text)
    for block in releases[1:]:
        names = re.findall(r"(?m)^###\s+(.+?)\s*$", block)
        dupes = sorted({n for n in names if names.count(n) > 1})
        if dupes:
            problems.append(f"duplicate sections in one release: {dupes}")
    return problems


def main(argv=None):
    parser = argparse.ArgumentParser(description="Generate Keep a Changelog output from git history.")
    parser.add_argument("repo", nargs="?", default=".", help="git repo path (default: current dir)")
    parser.add_argument("--since", help="only commits after this ref/tag")
    parser.add_argument("--out", default="CHANGELOG.md", help="output file (use - for stdout)")
    parser.add_argument("--title", default="Changelog")
    parser.add_argument("--version", default="Unreleased")
    parser.add_argument("--check", help="validate an existing changelog file and exit")
    args = parser.parse_args(argv)

    try:
        if args.check:
            problems = check_changelog(args.check)
            if problems:
                for p in problems:
                    print(f"ERROR: {p}", file=sys.stderr)
                return 1
            print(f"OK: {args.check} is a valid Keep a Changelog document")
            return 0
        doc = generate(args.repo, since=args.since, title=args.title, version=args.version)
    except ChangelogError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    if args.out == "-":
        sys.stdout.write(doc)
    else:
        with open(args.out, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(doc)
        print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
