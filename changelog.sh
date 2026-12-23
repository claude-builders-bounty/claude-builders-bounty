#!/usr/bin/env bash
# changelog.sh — Generate a structured CHANGELOG.md from git history
# Usage: bash changelog.sh [output_file]
# Defaults to CHANGELOG.md in the current directory.

set -euo pipefail

OUTPUT="${1:-CHANGELOG.md}"

# Find the last tag; if none, use the first commit
LAST_TAG=$(git describe --tags --abbrev=0 2>/dev/null || true)

if [ -n "$LAST_TAG" ]; then
  RANGE="${LAST_TAG}..HEAD"
  HEADER="## [Unreleased]"
else
  RANGE=""
  HEADER="## [Unreleased]"
fi

# Collect commits
if [ -n "$RANGE" ]; then
  COMMITS=$(git log "$RANGE" --pretty=format:"%s" --no-merges 2>/dev/null || true)
else
  COMMITS=$(git log --pretty=format:"%s" --no-merges 2>/dev/null || true)
fi

# Categorize
ADDED=""
FIXED=""
CHANGED=""
REMOVED=""
OTHER=""

while IFS= read -r line; do
  [ -z "$line" ] && continue
  # Strip leading whitespace
  line="${line#"${line%%[![:space:]]*}"}"
  # Determine category from conventional commit prefix
  lower=$(echo "$line" | tr '[:upper:]' '[:lower:]')
  case "$lower" in
    feat:*|feature:*|add:*) ADDED="${ADDED}- ${line#*: }"$'\n' ;;
    fix:*|bugfix:*|bug:*) FIXED="${FIXED}- ${line#*: }"$'\n' ;;
    change:*|refactor:*|update:*|chore:*) CHANGED="${CHANGED}- ${line#*: }"$'\n' ;;
    remove:*|delete:*|drop:*) REMOVED="${REMOVED}- ${line#*: }"$'\n' ;;
    *) OTHER="${OTHER}- ${line}"$'\n' ;;
  esac
done <<< "$COMMITS"

# Build output
{
  echo "# Changelog"
  echo ""
  echo "All notable changes to this project will be documented in this file."
  echo ""
  echo "$HEADER"
  echo ""

  if [ -n "$ADDED" ]; then
    echo "### Added"
    echo ""
    printf "%s" "$ADDED"
    echo ""
  fi

  if [ -n "$FIXED" ]; then
    echo "### Fixed"
    echo ""
    printf "%s" "$FIXED"
    echo ""
  fi

  if [ -n "$CHANGED" ]; then
    echo "### Changed"
    echo ""
    printf "%s" "$CHANGED"
    echo ""
  fi

  if [ -n "$REMOVED" ]; then
    echo "### Removed"
    echo ""
    printf "%s" "$REMOVED"
    echo ""
  fi

  if [ -n "$OTHER" ]; then
    echo "### Other"
    echo ""
    printf "%s" "$OTHER"
    echo ""
  fi
} > "$OUTPUT"

echo "Generated $OUTPUT"