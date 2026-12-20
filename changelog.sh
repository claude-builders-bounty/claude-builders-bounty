#!/usr/bin/env bash
set -eu
exec python3 - <<'PY'
"""Update only the generated section of the repository changelog."""
import os
from pathlib import Path
import re
import subprocess
import tempfile


def git(*args):
    return subprocess.check_output(["git", *args]).decode("utf-8", "replace").rstrip("\n")


def category(subject):
    prefix = re.split(r"[( !:]", subject.lower(), maxsplit=1)[0]
    if prefix in {"feat", "feature", "add", "added", "adds", "introduce"}:
        return "Added"
    if prefix in {"fix", "fixed", "fixes", "bugfix", "hotfix", "repair"}:
        return "Fixed"
    if prefix in {"remove", "removed", "removes", "delete", "deleted", "drop"}:
        return "Removed"
    return "Changed"


def render():
    groups = {key: [] for key in ("Added", "Fixed", "Changed", "Removed")}
    # Use hashes, not tag names, so unusual names cannot act as options.
    head = git("rev-parse", "--verify", "HEAD")
    revisions = [head]
    if git("tag", "--merged", head):
        base = git("describe", "--tags", "--abbrev=0", head)
        revisions.append("^" + git("rev-parse", "--verify", "refs/tags/" + base + "^{commit}"))
    fields = git("log", "--no-merges", "-z", "--format=%h%x00%s", *revisions)
    parts = fields.removesuffix("\0").split("\0")
    for commit, subject in zip(parts[::2], parts[1::2]):
        subject = subject or "(no subject)"
        safe = re.sub(r"([\\`*_{}\[\]()<>#|~!&])", r"\\\1", subject)
        groups[category(subject)].append(f"- {safe} (`{commit}`)")
    lines = ["## Unreleased"]
    for name, entries in groups.items():
        if entries:
            lines.extend(["", "### " + name, "", *entries])
    if len(lines) == 1:
        lines.extend(["", "_No changes since the latest tag._"])
    return "\n".join(lines)


def update():
    path = Path(git("rev-parse", "--show-toplevel")) / "CHANGELOG.md"
    if path.is_symlink():
        raise SystemExit("Refusing to replace a symbolic link.")
    old = path.read_bytes().decode("utf-8") if path.exists() else ""
    start, end = "<!-- changelog:start -->", "<!-- changelog:end -->"
    newline = "\r\n" if "\r\n" in old else "\n"
    block = (start + "\n" + render() + "\n" + end).replace("\n", newline)
    if start in old or end in old:
        if old.count(start) != 1 or old.count(end) != 1 or old.index(start) > old.index(end):
            raise SystemExit("Invalid changelog markers. File left unchanged.")
        new = old.split(start)[0] + block + old.split(end)[1]
    else:
        if re.search(r"(?im)^## +\[?unreleased\]? *\r?$", old):
            raise SystemExit("Existing Unreleased section: rename it or mark its boundaries first.")
        title = re.match(r"^# [^\r\n]+", old)
        heading = title.group() if title else "# Changelog"
        rest = old[title.end():] if title else old
        new = heading + newline * 2 + block + newline
        if rest:
            new += newline + rest.lstrip("\r\n")
    if new != old:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
            temp = Path(tmp.name)
            tmp.write(new.encode("utf-8"))
        try:
            temp.chmod(path.stat().st_mode & 0o777 if path.exists() else 0o644)
            os.replace(temp, path)
        finally:
            temp.unlink(missing_ok=True)


update()
PY
