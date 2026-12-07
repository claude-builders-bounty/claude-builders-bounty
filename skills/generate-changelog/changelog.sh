#!/usr/bin/env bash
set -euo pipefail

OUTPUT_FILE="${1:-CHANGELOG.md}"
VERSION_LABEL="${2:-Unreleased}"

if ! git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  echo "Error: must be run inside a git repository." >&2
  exit 1
fi

LAST_TAG="$(git describe --tags --abbrev=0 2>/dev/null || true)"
if [ -n "$LAST_TAG" ]; then
  RANGE="${LAST_TAG}..HEAD"
else
  RANGE="HEAD"
fi

python3 - "$RANGE" "$LAST_TAG" "$OUTPUT_FILE" "$VERSION_LABEL" << 'PYEOF'
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

commit_range, last_tag, output_file, version_label = sys.argv[1:5]

raw = subprocess.run(
    ["git", "log", commit_range, "--no-merges", "--pretty=format:%H%x1f%h%x1f%s%x1f%an"],
    capture_output=True,
    text=True,
    check=True,
).stdout.strip()

buckets: dict[str, list[str]] = {
    "Added": [],
    "Fixed": [],
    "Changed": [],
    "Removed": [],
}

def classify(subject: str) -> tuple[str, str]:
    s = subject.strip()
    m = re.match(r"^([a-zA-Z]+)(?:\([^)]+\))?!?:\s*(.+)$", s)
    if m:
        ctype = m.group(1).lower()
        desc = m.group(2).strip()
        if ctype in ("feat", "feature", "add"):
            return "Added", desc
        if ctype in ("fix", "bugfix", "hotfix", "sec", "security"):
            return "Fixed", desc
        if ctype in ("remove", "revert", "delete", "deprecate"):
            return "Removed", desc
        return "Changed", desc

    low = s.lower()
    if low.startswith(("add ", "create ", "implement ", "introduce ", "support ")):
        return "Added", s
    if low.startswith(("fix ", "resolve ", "patch ", "prevent ", "correct ")):
        return "Fixed", s
    if low.startswith(("remove ", "delete ", "drop ", "revert ", "deprecate ")):
        return "Removed", s
    return "Changed", s

if raw:
    for line in raw.splitlines():
        parts = line.split("\x1f")
        if len(parts) < 4:
            continue
        _, short_hash, subject, author = parts[:4]
        category, clean_desc = classify(subject)
        clean_desc = clean_desc[0].upper() + clean_desc[1:] if clean_desc else subject
        buckets[category].append(f"- {clean_desc} (`{short_hash}` — {author})")

today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
since_note = f" (since `{last_tag}`)" if last_tag else " (initial history)"
section_lines = [f"## [{version_label}] - {today}{since_note}", ""]

any_entries = False
for section in ("Added", "Fixed", "Changed", "Removed"):
    items = buckets[section]
    if items:
        any_entries = True
        section_lines.append(f"### {section}")
        section_lines.extend(items)
        section_lines.append("")

if not any_entries:
    section_lines.extend(["### Changed", "- No new commits since last tag.", ""])

nl = chr(10)
new_block = nl.join(section_lines).rstrip() + nl
out_path = Path(output_file)
header = "# Changelog" + nl + nl + "All notable changes to this project will be documented in this file." + nl + nl

if out_path.exists():
    existing = out_path.read_text(encoding="utf-8")
    if existing.startswith("# Changelog"):
        body_start = existing.find(nl + "## ")
        if body_start != -1:
            updated = existing[:body_start].rstrip() + nl + nl + new_block + nl + existing[body_start:].lstrip()
        else:
            updated = existing.rstrip() + nl + nl + new_block
    else:
        updated = header + new_block + nl + existing
else:
    updated = header + new_block

out_path.write_text(updated, encoding="utf-8")
print(f"Generated {out_path} ({sum(len(v) for v in buckets.values())} commits categorized).")
PYEOF
