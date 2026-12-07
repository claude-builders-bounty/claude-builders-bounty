#!/usr/bin/env python3
"""Turn git history into a Keep-a-Changelog style CHANGELOG.

Stdlib only (python 3.8+). Two outputs: markdown (default) and json.

Examples:
    python3 generate_changelog.py --since v1.2.0 --version 1.3.0
    python3 generate_changelog.py v1.2.0..HEAD --repo-url https://github.com/o/r
    python3 generate_changelog.py --since "2026-01-01" --format json -o out.json

Exit codes: 0 on success (an empty range is a success: nothing is written),
1 when --update is used with json, 2 on invalid arguments or a bad revision.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections import OrderedDict
from datetime import date

FIELD = "\x1f"
RECORD = "\x1e"
LOG_FORMAT = f"%H{FIELD}%an{FIELD}%ad{FIELD}%s{FIELD}%b{RECORD}"

# section key -> title, in Keep-a-Changelog order
SECTIONS = OrderedDict(
    [
        ("breaking", "Breaking Changes"),
        ("added", "Added"),
        ("changed", "Changed"),
        ("deprecated", "Deprecated"),
        ("removed", "Removed"),
        ("fixed", "Fixed"),
        ("other", "Other"),
    ]
)

INTRO = "All notable changes to this project will be documented in this file."
DEFAULT_PREAMBLE = f"# Changelog\n\n{INTRO}\n"

# Conventional Commit type -> section key. Everything that is not a feature,
# fix or removal is a change, as Keep-a-Changelog defines the word. The extra
# aliases let hand-written types such as `bugfix:` or `add:` classify too.
TYPE_ALIASES = {
    "feat": "added",
    "feature": "added",
    "add": "added",
    "adds": "added",
    "new": "added",
    "implement": "added",
    "implements": "added",
    "introduce": "added",
    "introduces": "added",
    "support": "added",
    "supports": "added",
    "fix": "fixed",
    "fixes": "fixed",
    "fixed": "fixed",
    "hotfix": "fixed",
    "bugfix": "fixed",
    "correct": "fixed",
    "corrects": "fixed",
    "perf": "changed",
    "performance": "changed",
    "refactor": "changed",
    "docs": "changed",
    "doc": "changed",
    "style": "changed",
    "test": "changed",
    "tests": "changed",
    "build": "changed",
    "ci": "changed",
    "chore": "changed",
    "deps": "changed",
    "dep": "changed",
    "dependency": "changed",
    "bump": "changed",
    "bumps": "changed",
    "change": "changed",
    "changes": "changed",
    "update": "changed",
    "updates": "changed",
    "improve": "changed",
    "improves": "changed",
    "remove": "removed",
    "removed": "removed",
    "delete": "removed",
    "deletes": "removed",
    "drop": "removed",
    "drops": "removed",
    "revert": "removed",
    "reverts": "removed",
    "deprecate": "deprecated",
    "deprecated": "deprecated",
    "deprecation": "deprecated",
}

CONVENTIONAL = re.compile(
    r"^(?P<type>[a-zA-Z]+)(?:\((?P<scope>[^)]*)\))?(?P<breaking>!)?:\s*(?P<desc>\S.*)$"
)
# Every commit whose subject starts with the word "Merge" is a merge/back-merge
# and carries no useful release note; "Merge stable into main" included.
MERGE_RE = re.compile(r"^Merge\b", re.I)
BREAKING_RE = re.compile(r"^BREAKING[ -]CHANGE:\s*(.+)$", re.M)
PR_SUFFIX_RE = re.compile(r"\s*\(#\d+\)\s*$")
COMMIT_SUFFIX_RE = re.compile(
    r"\s*(?:\(\[[0-9a-f]{7,40}\]\([^)]*\)\)|\([0-9a-f]{7,40}\))\s*$"
)

# Leading-word heuristics for subjects that are not Conventional Commits
# ("Fix crash on login", "Add retry", "Bump deps"). Anchored at the start and
# ending on a word boundary, so "prefix the output" is not a fix.
HEURISTIC_RULES = (
    (re.compile(
        r"^(?:hotfix|bugfix|bug-fix|fix(?:es|ed|ing)?|correct(?:s|ed|ing|ion)?)\b",
        re.I,
    ), "fixed"),
    (re.compile(r"^deprecat(?:e|es|ed|ing|ion)\b", re.I), "deprecated"),
    (re.compile(
        r"^(?:remov(?:e|es|ed|ing)|delet(?:e|es|ed|ing)|drop(?:s|ped|ping)?)\b",
        re.I,
    ), "removed"),
    (re.compile(r"^revert(?:s|ed|ing)?\b", re.I), "removed"),
    (re.compile(
        r"^(?:add(?:s|ed|ing)?|feat(?:ure)?s?|new|implement(?:s|ed|ing|ation)?"
        r"|introduc(?:e|es|ed|ing|tion)|support(?:s|ed|ing)?)\b",
        re.I,
    ), "added"),
    (re.compile(
        r"^(?:chang(?:e|es|ed|ing)|refactor(?:s|ed|ing)?|updat(?:e|es|ed|ing)"
        r"|improv(?:e|es|ed|ing)|perf(?:ormance)?|styl(?:e|es|ed|ing)|docs?"
        r"|documentation|build(?:s|ing)?|ci|chore(?:s)?|tests?(?:ing)?|dep(?:s)?"
        r"|dependenc(?:y|ies)|bump(?:s|ed|ing)?)\b",
        re.I,
    ), "changed"),
)

# Date shapes git's approxidate understands and we are willing to trust. Using
# our own list keeps a missing tag ("nosuchtag") from being silently treated as
# a date, which used to yield an empty changelog and exit 0.
DATE_RE = re.compile(
    r"""^(?:
        \d{4}(?:-\d{1,2}(?:-\d{1,2})?)?
        | \d{4}-\d{1,2}-\d{1,2}[T ]\d{1,2}:\d{2}(?::\d{2})?
        | \d{1,2}/\d{1,2}/\d{2,4}
        | today|yesterday|now
        | \d+\s+(?:second|minute|hour|day|week|month|year)s?\s+ago
        | last\s+(?:week|month|year)
        | (?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*
          \s+\d{1,2}(?:,?\s+\d{4})?
    )$""",
    re.I | re.X,
)

SECTION_SPLIT_RE = re.compile(r"(?m)^(?=##\s)")
BRACKET_HEADING_RE = re.compile(
    r"^##\s+\[(?P<version>[^\]]+)\](?:\s*-\s*(?P<date>.*))?\s*$"
)
PLAIN_HEADING_RE = re.compile(
    r"^##\s+(?P<version>\S+)(?:\s*-\s*(?P<date>.*))?\s*$"
)


class InvalidRevision(ValueError):
    """A --since/--until value that is neither a revision nor a date."""


def git(*args: str) -> str:
    # git writes UTF-8; decoding with the locale codec (cp936 on Windows) raises
    # UnicodeDecodeError inside subprocess' reader thread and yields stdout=None.
    proc = subprocess.run(
        ["git", *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode != 0:
        sys.stderr.write(proc.stderr or "git failed\n")
        raise SystemExit(proc.returncode)
    return proc.stdout


def last_tag() -> str | None:
    """The newest tag reachable from HEAD, or None when the repo has none."""
    try:
        proc = subprocess.run(
            ["git", "describe", "--tags", "--abbrev=0"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    except FileNotFoundError:
        return None
    if proc.returncode != 0:
        return None
    tag = proc.stdout.strip()
    return tag or None


def resolve_range(rev_range, since):
    """Default to `<last tag>..HEAD` so a release only sees new commits.

    ``--until`` needs no branch here: it is a log filter and is applied on top
    of whatever range this returns, so ``--until`` alone still works.
    """
    if rev_range:
        return rev_range, since
    if since:
        return None, since
    tag = last_tag()
    if tag:
        return f"{tag}..HEAD", None
    return None, None


def is_rev(ref: str) -> bool:
    """True when ``ref`` names a commit (tag, branch, sha) rather than a date."""
    if not ref:
        return False
    try:
        proc = subprocess.run(
            ["git", "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    except FileNotFoundError:
        return False
    return proc.returncode == 0


def validate_since(value: str) -> None:
    if value and not is_rev(value) and not DATE_RE.match(value):
        raise InvalidRevision(
            f"--since {value!r} is neither a valid revision nor a date"
        )


def validate_until(value: str) -> None:
    if not value:
        return
    if DATE_RE.match(value):
        return
    if is_rev(value):
        raise InvalidRevision(
            f"--until {value!r} expects a date; use a positional RANGE for revisions"
        )
    raise InvalidRevision(f"--until {value!r} is not a date")


def read_commits(rev_range: str | None, since: str | None, until: str | None):
    # `--since v1.2.0` reads naturally but git would treat it as a date and
    # silently return nothing; turn a revision into `<rev>..HEAD` instead.
    if rev_range is None and since and is_rev(since):
        rev_range, since = f"{since}..HEAD", None
    cmd = ["log", f"--pretty=format:{LOG_FORMAT}", "--date=short"]
    if rev_range:
        cmd.append(rev_range)
    if since:
        cmd.append(f"--since={since}")
    if until:
        cmd.append(f"--until={until}")
    commits = []
    for chunk in git(*cmd).split(RECORD):
        chunk = chunk.strip("\n")
        if not chunk:
            continue
        parts = chunk.split(FIELD)
        if len(parts) < 5:
            continue
        sha, author, day, subject, body = parts[0], parts[1], parts[2], parts[3], parts[4]
        commits.append(
            {
                "sha": sha,
                "short": sha[:7],
                "author": author,
                "date": day,
                "subject": subject.strip(),
                "body": body,
            }
        )
    return commits


def heuristic_section(subject: str) -> str | None:
    """Section key for a non-conventional subject, or None when unsure."""
    for pattern, key in HEURISTIC_RULES:
        if pattern.match(subject):
            return key
    return None


def normalize_desc(text: str) -> str:
    """Stable key used to collapse duplicate entries.

    Trailing PR references ((#123)) are ignored, as are case and whitespace, so
    the same change announced twice (direct commit + merged PR) appears once.
    """
    text = PR_SUFFIX_RE.sub("", (text or "").strip())
    return re.sub(r"\s+", " ", text).strip().casefold()


def classify(commit):
    subject = commit["subject"]
    if MERGE_RE.search(subject):
        return None

    breaking_msg = BREAKING_RE.search(commit["body"] or "")
    breaking_note = breaking_msg.group(1).strip() if breaking_msg else ""
    match = CONVENTIONAL.match(subject)

    if not match:
        section = "breaking" if breaking_msg else (heuristic_section(subject) or "other")
        return {
            "type": section,
            "scope": "",
            "desc": subject,
            "breaking": bool(breaking_msg),
            "raw": True,
            "breaking_note": breaking_note,
        }

    raw_type = match.group("type").lower()
    ctype = TYPE_ALIASES.get(raw_type, "other")

    return {
        "type": ctype,
        "scope": (match.group("scope") or "").strip(),
        "desc": match.group("desc").strip(),
        # an explicit `fix!:` wins; a BREAKING CHANGE trailer also promotes
        "breaking": bool(match.group("breaking")) or bool(breaking_msg),
        "raw": False,
        "breaking_note": breaking_note,
    }


def collect(commits):
    """Return {section_key: [entries]} de-duplicated by normalized description."""
    grouped: OrderedDict[str, list] = OrderedDict((k, []) for k in SECTIONS)
    seen = set()

    for commit in commits:
        entry = classify(commit)
        if entry is None:
            continue
        key = "breaking" if entry["breaking"] else entry["type"]
        signature = normalize_desc(entry["desc"])
        if signature in seen:
            continue
        seen.add(signature)
        entry["commit"] = commit["short"]
        entry["author"] = commit["author"]
        entry["date"] = commit["date"]
        grouped[key].append(entry)

    return {k: v for k, v in grouped.items() if v}


def render_markdown(grouped, version, repo_url, today):
    repo_url = repo_url.rstrip("/") if repo_url else None
    heading = f"## [{version}]"
    # Unreleased has no release date yet; stamping one would be a lie and would
    # also make repeated --update runs produce different headings.
    if version.strip().casefold() != "unreleased":
        heading += f" - {today}"
    lines = [heading, ""]
    for key, title in SECTIONS.items():
        entries = grouped.get(key)
        if not entries:
            continue
        lines.append(f"### {title}")
        for entry in entries:
            scope = f"**{entry['scope']}:** " if entry["scope"] else ""
            text = f"- {scope}{entry['desc']}"
            if repo_url:
                text += f" ([{entry['commit']}]({repo_url}/commit/{entry['commit']}))"
            else:
                text += f" ({entry['commit']})"
            lines.append(text)
            if entry.get("breaking_note"):
                lines.append(f"  - {entry['breaking_note']}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def render_json(grouped, version, today):
    return json.dumps(
        {"version": version, "date": today, "sections": grouped},
        indent=2,
        ensure_ascii=False,
    ) + "\n"


def read_text(path: str) -> str:
    """Read a changelog as-is; missing files are an empty document."""
    try:
        # newline="" keeps the bytes' line endings so normalize_newlines() can
        # make the whole document LF before we write it back.
        with open(path, encoding="utf-8", newline="") as handle:
            return handle.read()
    except FileNotFoundError:
        return ""


def write_text(path: str, text: str) -> None:
    # newline="\n" stops Windows from turning every line into CRLF.
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def normalize_newlines(text: str) -> str:
    return (text or "").replace("\r\n", "\n").replace("\r", "\n")


def split_preamble(text: str):
    """Split a changelog into (everything before the first ##, the sections)."""
    text = normalize_newlines(text)
    match = SECTION_SPLIT_RE.search(text)
    if not match:
        return text, ""
    return text[: match.start()], text[match.start():]


def split_sections(rest: str):
    parts = SECTION_SPLIT_RE.split(rest)
    return [part.strip("\n") for part in parts if part.strip()]


def build_preamble(preamble: str) -> str:
    """Return the H1 + intro block a new section is inserted after.

    An existing H1 is kept even when it is not literally "# Changelog" (some
    projects title it after themselves); a fragment with no H1 gets the default
    header plus intro so the result is always a full changelog.
    """
    preamble = preamble.strip("\n")
    if not preamble:
        return DEFAULT_PREAMBLE + "\n"
    if not re.search(r"(?m)^#\s+\S", preamble):
        preamble = DEFAULT_PREAMBLE + "\n" + preamble
    return preamble + "\n\n"


def section_version(heading: str) -> str | None:
    line = heading.strip()
    match = BRACKET_HEADING_RE.match(line) or PLAIN_HEADING_RE.match(line)
    if not match:
        return None
    return match.group("version").strip()


def parse_release_body(text: str):
    """Split one `##` section into (heading line, OrderedDict title -> lines)."""
    lines = text.strip("\n").split("\n")
    heading = lines[0] if lines else ""
    groups: OrderedDict[str, list] = OrderedDict()
    title = None
    for line in lines[1:]:
        if line.startswith("### "):
            title = line[4:].strip()
            groups.setdefault(title, [])
        elif title is not None:
            groups[title].append(line)
    return heading, groups


def split_entries(lines):
    """Return (lines before the first bullet, [[bullet, ...note lines], ...])."""
    extra = []
    entries = []
    current = None
    for line in lines:
        if line.startswith("- "):
            current = [line]
            entries.append(current)
        elif current is not None and (line.startswith((" ", "\t")) or line.strip()):
            current.append(line)
        elif line.strip() and current is None:
            extra.append(line)
    return extra, entries


def entry_key(entry) -> str:
    text = entry[0].strip()
    if text.startswith("- "):
        text = text[2:]
    text = COMMIT_SUFFIX_RE.sub("", text)
    return normalize_desc(text)


def merge_unreleased(existing_section: str, new_body: str) -> str:
    """Fold a generated Unreleased body into the existing one, entry by entry."""
    heading, existing_groups = parse_release_body(existing_section)
    _, new_groups = parse_release_body(new_body)

    merged: OrderedDict[str, tuple] = OrderedDict()
    for title, lines in new_groups.items():
        extra, entries = split_entries(lines)
        merged[title] = [extra, entries, {entry_key(e) for e in entries}]

    for title, lines in existing_groups.items():
        extra, entries = split_entries(lines)
        if title not in merged:
            merged[title] = [extra, entries, {entry_key(e) for e in entries}]
            continue
        target = merged[title]
        for entry in entries:
            key = entry_key(entry)
            if key and key not in target[2]:
                target[1].append(entry)
                target[2].add(key)

    out = [heading or "## [Unreleased]", ""]
    for title, (extra, entries, _) in merged.items():
        if not entries and not extra:
            continue
        out.append(f"### {title}")
        out.extend(extra)
        for entry in entries:
            out.extend(entry)
        out.append("")
    return "\n".join(out).rstrip("\n")


def build_changelog(existing: str, body: str, version: str) -> str:
    """Insert/replace the ``version`` section in an existing changelog text.

    Re-running with the same version replaces that section instead of adding a
    second identical heading; a new version is inserted right after the intro
    paragraph, above every older release.
    """
    preamble_text, rest = split_preamble(existing)
    preamble = build_preamble(preamble_text)
    sections = split_sections(rest)

    target = version.strip().casefold()
    for index, section in enumerate(sections):
        heading = section.split("\n", 1)[0]
        if (section_version(heading) or "").casefold() == target:
            if target == "unreleased":
                sections[index] = merge_unreleased(section, body)
            else:
                sections[index] = body.strip("\n")
            break
    else:
        sections.insert(0, body.strip("\n"))

    rendered = [section.strip("\n") for section in sections if section.strip()]
    return preamble + "\n\n".join(rendered) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("rev_range", nargs="?", help="git range, e.g. v1.2.0..HEAD")
    parser.add_argument("--since", help="only commits after this date/tag")
    parser.add_argument("--until", help="only commits before this date")
    parser.add_argument("--all", action="store_true",
                        help="use the full history instead of since the last tag")
    parser.add_argument("--version", default="Unreleased", help="heading version label")
    parser.add_argument("--repo-url", help="base repo URL used to link commits")
    parser.add_argument("--format", choices=["markdown", "json"], default="markdown")
    parser.add_argument("--output", "-o", help="write to file instead of stdout")
    parser.add_argument("--update", metavar="FILE", help="prepend into an existing changelog")
    parser.add_argument("--today", default=date.today().isoformat(), help=argparse.SUPPRESS)
    args = parser.parse_args(argv)

    if args.rev_range and args.since:
        parser.error("--since cannot be combined with a positional git range")
    if args.rev_range and args.all:
        parser.error("--all cannot be combined with a positional git range")
    if args.update and args.output:
        parser.error("--update and -o are mutually exclusive")
    if args.update and args.format != "markdown":
        sys.stderr.write(
            "generate_changelog: --update only supports markdown; "
            "use -o with --format json instead\n"
        )
        return 1

    try:
        validate_since(args.since)
        validate_until(args.until)
    except InvalidRevision as exc:
        parser.error(str(exc))

    repo_url = args.repo_url.rstrip("/") if args.repo_url else None

    if args.all:
        rev_range, since = args.rev_range, args.since
    else:
        rev_range, since = resolve_range(args.rev_range, args.since)

    commits = read_commits(rev_range, since, args.until)
    grouped = collect(commits)

    # An empty range must not produce an empty heading, create a file, or touch
    # an existing changelog; saying nothing and exiting 0 is the contract.
    if not grouped:
        sys.stderr.write(
            "generate_changelog: no changelog entries in range; nothing written\n"
        )
        return 0

    if args.format == "json":
        document = render_json(grouped, args.version, args.today)
    else:
        body = render_markdown(grouped, args.version, repo_url, args.today)
        target = args.update or args.output
        if not target:
            sys.stdout.write(body)
            return 0
        existing = read_text(target)
        if args.update or existing.strip():
            # Existing full changelog: insert after its H1/intro, replacing an
            # identical version section (idempotent). Existing fragment: the
            # builder prepends the header + intro once.
            document = build_changelog(existing, body, args.version)
        else:
            document = DEFAULT_PREAMBLE + "\n" + body
        write_text(target, document)
        print(
            f"wrote {target} ({len(commits)} commits, "
            f"{sum(len(v) for v in grouped.values())} entries)",
            file=sys.stderr,
        )
        return 0

    target = args.output
    if not target:
        sys.stdout.write(document)
        return 0
    write_text(target, document)
    print(
        f"wrote {target} ({len(commits)} commits, "
        f"{sum(len(v) for v in grouped.values())} entries)",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
