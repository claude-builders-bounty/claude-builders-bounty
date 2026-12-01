#!/usr/bin/env python3
"""Generate categorized changelogs with Git and the Python standard library."""

from __future__ import annotations

import argparse
import html
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
from dataclasses import dataclass

CATEGORIES = ("Added", "Fixed", "Changed", "Removed")
START = "<!-- generate-changelog:start -->"
END = "<!-- generate-changelog:end -->"
TYPE_CATEGORY = {
    "feat": "Added", "feature": "Added", "fix": "Fixed",
    "bugfix": "Fixed", "hotfix": "Fixed", "security": "Fixed",
    "remove": "Removed", "delete": "Removed", "drop": "Removed",
    **dict.fromkeys(("refactor", "perf", "docs", "chore", "build", "ci",
                     "test", "style", "deps", "deprecate", "revert"), "Changed"),
}
CONVENTIONAL = re.compile(
    r"^(?P<type>[a-zA-Z][a-zA-Z0-9-]*)(?:\((?P<scope>[^)\r\n]+)\))?"
    r"(?P<breaking>!)?:\s*(?P<description>.+)$"
)
VERBS = (
    (r"^(?:add(?:s|ed|ing)?|introduc(?:e|es|ed|ing)|implement(?:s|ed|ing)?|create[sd]?)\b", "Added"),
    (r"^(?:fix(?:es|ed|ing)?|resolve[sd]?|repair(?:s|ed|ing)?|patch(?:es|ed|ing)?)\b", "Fixed"),
    (r"^(?:remove[sd]?|removing|delete[sd]?|deleting|drop(?:s|ped|ping)?)\b", "Removed"),
)


class ChangelogError(Exception):
    """An actionable failure that must leave the destination unchanged."""


@dataclass(frozen=True)
class Commit:
    oid: str
    parents: tuple[str, ...]
    message: str


@dataclass(frozen=True)
class Entry:
    oid: str
    category: str
    description: str
    scope: str = ""
    breaking: bool = False


def git(repo: Path, *args: str, allow_failure: bool = False) -> subprocess.CompletedProcess:
    try:
        result = subprocess.run(
            ["git", "--no-pager", "-c", "log.showSignature=false", "-C", str(repo), *args],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
        )
    except FileNotFoundError as exc:
        raise ChangelogError("Git is required; install Git and retry.") from exc
    if result.returncode and not allow_failure:
        detail = result.stderr.decode("utf-8", errors="replace").strip()
        raise ChangelogError(f"Git failed ({args[0]}): {detail}")
    return result


def git_text(repo: Path, *args: str) -> str:
    return git(repo, *args).stdout.decode("utf-8", errors="replace").strip()


def resolve_commit(repo: Path, ref: str) -> str:
    result = git(repo, "rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}",
                 allow_failure=True)
    if result.returncode:
        raise ChangelogError(f"Cannot resolve revision {ref!r} to a commit. "
                             "Check the revision and ensure the repository has commits.")
    return result.stdout.decode("ascii").strip()


def history(repo: Path, since: str | None, until: str) -> tuple[Path, str | None, str, list[Commit]]:
    root = Path(git_text(repo, "rev-parse", "--show-toplevel"))
    if git_text(root, "rev-parse", "--is-shallow-repository") == "true":
        raise ChangelogError("Shallow history cannot establish a complete range. "
                             "Run git fetch --unshallow --tags explicitly, then retry.")
    head = resolve_commit(root, until)
    if since is not None:
        base = resolve_commit(root, since)
        if git(root, "merge-base", "--is-ancestor", base, head, allow_failure=True).returncode:
            raise ChangelogError("--since must be an ancestor of --until.")
    else:
        # Query reachable tags separately so a Git failure is never treated as no tags.
        tags = git_text(root, "tag", "--merged", head)
        base = resolve_commit(root, git_text(root, "describe", "--tags", "--abbrev=0", head)) if tags else None
    revisions = [head] + ([f"^{base}"] if base else [])
    raw = git(root, "log", "--topo-order", "--reverse", "--encoding=UTF-8", "-z",
              "--format=%H%x00%P%x00%B", *revisions, "--").stdout
    fields = raw.split(b"\0")
    if fields[-1] == b"":
        fields.pop()
    if len(fields) % 3:
        raise ChangelogError("Malformed Git output (a commit message may contain NUL bytes).")
    commits = [Commit(fields[i].decode("ascii"), tuple(fields[i + 1].decode("ascii").split()),
                      fields[i + 2].decode("utf-8", errors="replace"))
               for i in range(0, len(fields), 3)]
    return root, base, head, commits


def classify(commit: Commit) -> Entry:
    lines = commit.message.splitlines()
    subject = lines[0].strip() if lines else "(empty commit message)"
    subject = subject or "(empty commit message)"
    body = "\n".join(lines[1:])
    match = CONVENTIONAL.match(subject)
    breaking = bool(re.search(r"^BREAKING(?: CHANGE|-CHANGE):", body, re.MULTILINE))
    scope = ""
    category = "Changed"
    description = subject
    if match:
        kind = match["type"].lower()
        category = TYPE_CATEGORY.get(kind, "Changed")
        description = match["description"].strip()
        scope = match["scope"] or ""
        breaking = breaking or bool(match["breaking"])
    elif not re.match(r'^revert\b', subject, re.IGNORECASE):
        for pattern, candidate in VERBS:
            if re.match(pattern, subject, re.IGNORECASE):
                category = candidate
                break
    return Entry(commit.oid, category, description, scope, breaking)


def escape(text: str) -> str:
    # Keep commit data from becoming HTML, Markdown links, or generated-block markers.
    text = " ".join(text.split())
    text = "".join(char if char.isprintable() else " " for char in text)
    return re.sub(r"([\\`*_\[\]{}()#!|])", r"\\\1", html.escape(text, quote=False))


def github_url(repo: Path) -> str | None:
    result = git(repo, "remote", "get-url", "origin", allow_failure=True)
    remote = result.stdout.decode("utf-8", errors="replace").strip()
    match = re.fullmatch(r"(?:https://github\.com/|git@github\.com:)([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+?)(?:\.git)?/?", remote)
    return f"https://github.com/{match[1]}" if match else None


def render(entries: list[Entry], base: str | None, head: str, remote: str | None) -> str:
    lines = [START, "## [Unreleased]", "",
             f"<!-- range: {base or 'root'}..{head} -->", ""]
    for category in CATEGORIES:
        selected = [entry for entry in entries if entry.category == category]
        if not selected:
            continue
        lines.extend([f"### {category}", ""])
        for entry in selected:
            scope = f"**{escape(entry.scope)}:** " if entry.scope else ""
            breaking = "**BREAKING:** " if entry.breaking else ""
            ref = f"[`{entry.oid[:12]}`]({remote}/commit/{entry.oid})" if remote else f"`{entry.oid[:12]}`"
            lines.append(f"- {breaking}{scope}{escape(entry.description)} ({ref})")
        lines.append("")
    if not entries:
        lines.extend(["No changes in the selected range.", ""])
    lines.append(END)
    return "\n".join(lines) + "\n"


def update_document(existing: bytes | None, block: str) -> bytes:
    generated = block.encode("utf-8")
    if existing is None:
        return b"# Changelog\n\n" + generated
    start, end = START.encode(), END.encode()
    if start in existing or end in existing:
        if existing.count(start) != 1 or existing.count(end) != 1:
            raise ChangelogError("Malformed generated markers; restore a single complete block first.")
        left, right = existing.index(start), existing.index(end)
        if right < left:
            raise ChangelogError("Generated block end precedes its start.")
        right += len(end)
        if existing[right:right + 2] == b"\r\n":
            right += 2
        elif existing[right:right + 1] == b"\n":
            right += 1
        return existing[:left] + generated + existing[right:]
    if re.search(rb"(?im)^##[ \t]+\[?unreleased\b", existing):
        raise ChangelogError("Existing manual Unreleased section; choose a separate --output file.")
    if not re.match(rb"\A# Changelog[ \t]*\r?\n", existing, re.IGNORECASE):
        raise ChangelogError("Existing file has no recognized Changelog title; choose a separate --output file.")
    # Insert before the first release heading, leaving all existing bytes intact.
    release = re.search(rb"(?m)^##[ \t]+", existing)
    pos = release.start() if release else len(existing)
    prefix = existing[:pos]
    separator = b"" if prefix.endswith(b"\n\n") else (b"\n" if prefix.endswith(b"\n") else b"\n\n")
    return prefix + separator + generated + b"\n" + existing[pos:]


def read_destination(path: Path) -> bytes | None:
    if path.is_symlink():
        raise ChangelogError("Refusing a symlink output; choose a regular file.")
    if path.exists():
        if not path.is_file():
            raise ChangelogError("Output must be a regular file.")
        return path.read_bytes()
    return None


def atomic_write(path: Path, content: bytes, original: bytes | None) -> bool:
    if content == original:
        return False
    if not path.parent.is_dir():
        raise ChangelogError("Output directory does not exist; create it explicitly first.")
    mode = stat.S_IMODE(path.stat().st_mode) if original is not None else 0o644
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=f".{path.name}.", delete=False) as handle:
            temporary = Path(handle.name)
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(temporary, mode)
        if read_destination(path) != original:
            raise ChangelogError("Output changed during generation; retry after reviewing that edit.")
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return True


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument("--repo", type=Path, default=Path.cwd(), help="Repository (default: current directory)")
    result.add_argument("--since", metavar="REF", help="Exclusive ancestor commit/tag; default: nearest reachable tag")
    result.add_argument("--until", metavar="REF", default="HEAD", help="Inclusive endpoint (default: HEAD)")
    result.add_argument("--output", type=Path, default=Path("CHANGELOG.md"), help="Output path, relative to repository root")
    result.add_argument("--dry-run", action="store_true", help="Print proposed document; do not write")
    result.add_argument("--include-merges", action="store_true", help="Include commits with multiple parents")
    return result


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        root, base, head, commits = history(args.repo, args.since, args.until)
        selected = [c for c in commits if args.include_merges or len(c.parents) < 2]
        entries = [classify(commit) for commit in selected]
        output = args.output if args.output.is_absolute() else root / args.output
        original = read_destination(output)
        content = update_document(original, render(entries, base, head, github_url(root)))
        if args.dry_run:
            sys.stdout.buffer.write(content)
        else:
            changed = atomic_write(output, content, original)
            print(f"{'Updated' if changed else 'Unchanged'}: {output}", file=sys.stderr)
        counts = ", ".join(f"{category}={sum(e.category == category for e in entries)}" for category in CATEGORIES)
        print(f"{len(commits)} commits; {len(commits) - len(selected)} merges skipped; {counts}", file=sys.stderr)
        if base is None:
            print("No reachable tag: using full reachable history.", file=sys.stderr)
        return 0
    except (ChangelogError, OSError, UnicodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
