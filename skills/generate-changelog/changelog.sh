#!/usr/bin/env bash
# changelog.sh — generate a structured CHANGELOG.md from git history.
# Zero dependencies beyond git + awk/sed. Works on any repo.
#
# Usage:
#   bash changelog.sh [--since REF] [--output FILE] [--version VER] [--dry-run] [--prepend]
#
# Defaults: range = last git tag..HEAD (or full history if no tags),
#           output = CHANGELOG.md in repo root (overwrites unless --prepend).
set -euo pipefail

SINCE=""
OUTPUT="CHANGELOG.md"
VERSION=""
DRY_RUN=0
PREPEND=0

usage() { sed -n '2,10p' "$0"; exit "${1:-0}"; }

while [[ $# -gt 0 ]]; do
  case "$1" in
    --since)    SINCE="$2"; shift 2;;
    --output)   OUTPUT="$2"; shift 2;;
    --version)  VERSION="$2"; shift 2;;
    --dry-run)  DRY_RUN=1; shift;;
    --prepend)  PREPEND=1; shift;;
    -h|--help)  usage 0;;
    *) echo "unknown arg: $1" >&2; usage 1;;
  esac
done

cd "$(git rev-parse --show-toplevel)"

# --- resolve commit range ---------------------------------------------------
if [[ -n "$SINCE" ]]; then
  RANGE="$SINCE..HEAD"
  LABEL="${SINCE}..HEAD"
elif LAST_TAG="$(git describe --tags --abbrev=0 2>/dev/null)"; then
  RANGE="$LAST_TAG..HEAD"
  LABEL="$LAST_TAG..HEAD"
else
  RANGE="HEAD"
  LABEL="all commits (no tags found)"
fi

COUNT="$(git rev-list --count --no-merges $RANGE 2>/dev/null || echo 0)"
if [[ "$COUNT" -eq 0 ]]; then
  echo "No commits in range $LABEL — nothing to generate." >&2
  exit 0
fi

# --- categorize -------------------------------------------------------------
# Emit "CATEGORY<TAB>subject" lines, one per commit.
git log --no-merges --reverse --pretty=format:'%s' "$RANGE" | awk '
BEGIN { FS="\t" }
{
  s=$0; low=tolower(s); cat="Changed"
  # conventional-commit prefix wins
  if (s ~ /^(feat|add|added|new|feature)(\(|:|!)/ || low ~ /^(add|added|new|introduc)/) cat="Added"
  else if (s ~ /^(fix|bugfix|hotfix|patch)(\(|:|!)/ || low ~ /^(fix|bug|hotfix|repair|resolve)/) cat="Fixed"
  else if (s ~ /^(remove|rm|drop|delete|deprecat|breaking)(\(|:|!)/ || low ~ /^(remove|drop|delete|deprecat|breaking|breaking change)/) cat="Removed"
  else if (s ~ /^(refactor|perf|style|docs|doc|chore|deps|build|ci|test|tests|revert|update|bump|upgrade|improve|optimize)(\(|:|!)/) cat="Changed"
  else if (low ~ /(add|introduc|support|implement|new )/) cat="Added"
  else if (low ~ /(fix|bug|crash|error|regression|incorrect)/) cat="Fixed"
  else if (low ~ /(remov|drop|delet|deprecat|breaking)/) cat="Removed"
  print cat "\t" s
}' | awk -F'\t' '!seen[$2]++ {print}' > /tmp/changelog_entries.$$
trap 'rm -f /tmp/changelog_entries.$$' EXIT

# --- render -----------------------------------------------------------------
TODAY="$(date +%Y-%m-%d)"
if [[ -n "$VERSION" ]]; then HEADER="## [$VERSION] - $TODAY"; else HEADER="## Unreleased"; fi

{
  echo "$HEADER"
  echo ""
  echo "_Generated from \`$LABEL\` ($COUNT commit(s)) on $TODAY._"
  echo ""
  for cat in Added Fixed Changed Removed; do
    if awk -F'\t' -v c="$cat" '$1==c' /tmp/changelog_entries.$$ | grep -q .; then
      echo "### $cat"
      echo ""
      awk -F'\t' -v c="$cat" '$1==c {sub(/^[^\t]*\t/,""); print "- " $0}' /tmp/changelog_entries.$$
      echo ""
    fi
  done
} > /tmp/changelog_body.$$

if [[ $DRY_RUN -eq 1 ]]; then
  cat /tmp/changelog_body.$$
  exit 0
fi

if [[ $PREPEND -eq 1 && -f "$OUTPUT" ]]; then
  # keep existing content below the new entry
  { cat /tmp/changelog_body.$$; echo ""; cat "$OUTPUT"; } > "$OUTPUT.new" && mv "$OUTPUT.new" "$OUTPUT"
else
  { cat /tmp/changelog_body.$$; } > "$OUTPUT"
fi

echo "Wrote $OUTPUT ($COUNT commits, range: $LABEL)"
