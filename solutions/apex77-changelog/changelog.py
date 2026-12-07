import argparse
import re
import subprocess
from pathlib import Path
from datetime import date

def git(repo, *args):
    return subprocess.check_output(
        ["git", "-C", str(repo), *args],
        text=True
    ).strip()

def category(message):
    rules = [
        ("Removed", r"^(remove|delete|drop|revert)\b"),
        ("Fixed", r"^(fix|bugfix|hotfix|repair)\b"),
        ("Added", r"^(feat|feature|add|introduce)\b")
    ]
    for name, pattern in rules:
        if re.search(pattern, message, re.I):
            return name
    return "Changed"

def generate(repo):
    git(repo, "rev-parse", "--git-dir")

    result = subprocess.run(
        ["git", "-C", str(repo), "describe",
         "--tags", "--abbrev=0"],
        capture_output=True,
        text=True
    )

    tag = result.stdout.strip() if result.returncode == 0 else ""
    revision = tag + "..HEAD" if tag else "HEAD"

    history = git(
        repo, "log", "--no-merges",
        "--format=%h%x09%s", revision
    )

    groups = {
        "Added": [],
        "Fixed": [],
        "Changed": [],
        "Removed": []
    }

    for line in history.splitlines():
        sha, message = line.split("\t", 1)
        groups[category(message)].append(
            f"- {message} (`{sha}`)"
        )

    lines = [
        "# Changelog",
        "",
        f"## Unreleased - {date.today()}",
        "",
        f"Base: {tag or 'Initial history'}",
        ""
    ]

    for name, entries in groups.items():
        lines.extend([
            f"### {name}", ""
        ])
        lines.extend(entries or ["- None"])
        lines.append("")

    return "\n".join(lines)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", default=".")
    parser.add_argument(
        "--output", default="CHANGELOG.md"
    )
    parser.add_argument(
        "--overwrite", action="store_true"
    )
    args = parser.parse_args()

    output = Path(args.output)
    content = generate(args.repo)

    mode = "w" if args.overwrite else "x"
    with output.open(mode) as f:
        f.write(content)

    print("CHANGELOG GENERATED:", output)

if __name__ == "__main__":
    main()
