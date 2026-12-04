"""Generate the Unreleased section of a Markdown changelog using local Git data."""
import os
import re
import subprocess
import tempfile
from pathlib import Path


def git(*args, check=True):
    return subprocess.run(
        ["git", *args], capture_output=True, check=check,
        encoding="utf-8", errors="replace"
    )


def category(subject):
    rules = {
        "Added": r"feat(?:ure)?|add(?:ed|s)?|introduce",
        "Fixed": r"fix(?:ed|es)?|bugfix|revert|correct",
        "Removed": r"remove(?:d|s)?|drop(?:ped|s)?|delete",
    }
    for name, pattern in rules.items():
        if re.match(r"^(?:" + pattern + r")\b", subject, re.I):
            return name
    return "Changed"


def main():
    root = Path(git("rev-parse", "--show-toplevel").stdout.strip())
    tag = git("describe", "--tags", "--abbrev=0", check=False).stdout.strip()
    revisions = [f"{tag}..HEAD"] if tag else ["HEAD"]
    subjects = git("log", "--no-merges", "--format=%s", *revisions).stdout.splitlines()
    groups = {name: [] for name in ("Added", "Fixed", "Changed", "Removed")}
    for subject in subjects:
        groups[category(subject)].append(subject)
    section = ["## [Unreleased]", ""]
    for name, entries in groups.items():
        if entries:
            section.extend([f"### {name}", "", *["- " + s for s in entries], ""])
    if not subjects:
        section.extend(["No changes.", ""])
    path = root / "CHANGELOG.md"
    existing = path.read_text(encoding="utf-8") if path.exists() else "# Changelog\n\n"
    # Preserve the introduction and the complete history of earlier releases.
    block = re.compile(r"^## (?:\[Unreleased\]|Unreleased)[ \t]*$.*?(?=^## |\Z)", re.M | re.S | re.I)
    unreleased = "\n".join(section) + "\n"
    if block.search(existing):
        output = block.sub(lambda _: unreleased, existing, count=1)
    else:
        first_release = re.search(r"^## ", existing, re.M)
        index = first_release.start() if first_release else len(existing)
        output = existing[:index].rstrip() + "\n\n" + unreleased + existing[index:]
    with tempfile.NamedTemporaryFile("w", dir=root, delete=False, encoding="utf-8", newline="\n") as tmp:
        tmp.write(output)
    os.replace(tmp.name, path)


if __name__ == "__main__":
    main()
