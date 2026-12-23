#!/usr/bin/env bash
# Generate a structured CHANGELOG.md from git history.
# Usage: bash changelog.sh [output_file]
set -euo pipefail

OUT="${1:-CHANGELOG.md}"
REPO_ROOT="$(git rev-parse --show-toplevel)"
cd "$REPO_ROOT"

# Find the last tag (if any)
LAST_TAG="$(git describe --tags --abbrev=0 2>/dev/null || echo '')"

if [ -n "$LAST_TAG" ]; then
  RANGE="${LAST_TAG}..HEAD"
  HEADER="## Unreleased"
else
  RANGE=""
  HEADER="## All changes"
fi

# Collect commits
if [ -n "$RANGE" ]; then
  COMMITS="$(git log "$RANGE" --pretty=format:'%s')"
else
  COMMITS="$(git log --pretty=format:'%s')"
fi

# Categorize
ADDED=""; FIXED=""; CHANGED=""; REMOVED=""
while IFS= read -r msg; do
  [ -z "$msg" ] && continue
  case "$msg" in
    [Aa]dd*|[Ff]eat*) ADDED="${ADDED}- ${msg}"$'\n' ;;
    [Ff]ix*|[Bb]ug*) FIXED="${FIXED}- ${msg}"$'\n' ;;
    [Rr]emove*|[Dd]elete*) REMOVED="${REMOVED}- ${msg}"$'\n' ;;
    *) CHANGED="${CHANGED}- ${msg}"$'\n' ;;
  esac
done <<< "$COMMITS"

# Write
{
  echo "# Changelog"
  echo ""
  echo "$HEADER"
  echo ""
  if [ -n "$ADDED" ]; then echo "### Added"; echo ""; echo -n "$ADDED"; echo ""; fi
  if [ -n "$FIXED" ]; then echo "### Fixed"; echo ""; echo -n "$FIXED"; echo ""; fi
  if [ -n "$CHANGED" ]; then echo "### Changed"; echo ""; echo -n "$CHANGED"; echo ""; fi
  if [ -n "$REMOVED" ]; then echo "### Removed"; echo ""; echo -n "$REMOVED"; echo ""; fi
} > "$OUT"

echo "Generated $OUT"
