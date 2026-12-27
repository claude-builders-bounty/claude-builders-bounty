import argparse
import re
import subprocess
from pathlib import Path

def git(*args):
    return subprocess.check_output(["git", *args], encoding="utf8", errors="replace").strip()

def category(subject):
    word = re.match(r"[a-z]+", subject.lower())
    key = word[0] if word else ""
    if key in ("add", "added", "feat", "feature", "introduce"):
        return "Added"
    if key in ("fix", "fixed", "fixes", "bugfix", "hotfix", "repair"):
        return "Fixed"
    if key in ("remove", "removed", "drop", "delete"):
        return "Removed"
    return "Changed"

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="CHANGELOG.md")
    args = parser.parse_args()
    tag = git("describe", "--tags", "--abbrev=0") if git("tag", "--merged", "HEAD") else ""
    groups = {k: [] for k in ("Added", "Fixed", "Changed", "Removed")}
    for line in git("log", "--format=%h%x09%s", tag+"..HEAD" if tag else "HEAD", "--").splitlines():
        sha, _, title = line.partition("\t")
        groups[category(title)].append(f"- {title or '(untitled)'} (`{sha}`)")
    lines = ["# Changelog", "", "## Unreleased", "", "Since " + (f"`{tag}`" if tag else "the first commit (inclusive)"), ""]
    for name, entries in groups.items():
        lines.extend(["### " + name, "", *(entries or ["_None_"]), ""])
    with Path(args.output).open("x", encoding="utf8") as out:
        out.write("\n".join(lines))

if __name__ == "__main__":
    main()
