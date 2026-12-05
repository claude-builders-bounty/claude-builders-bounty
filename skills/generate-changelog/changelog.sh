#!/usr/bin/env bash
# Generate a structured CHANGELOG.md from git history since the last tag.
# Usage: bash changelog.sh [repo-dir] [output-file]
set -euo pipefail

REPO_DIR="${1:-.}"
OUTPUT="${2:-CHANGELOG.md}"

cd "$REPO_DIR"

LAST_TAG="$(git describe --tags --abbrev=0 2>/dev/null || true)"
if [ -n "$LAST_TAG" ]; then
  RANGE="${LAST_TAG}..HEAD"
  HEADER="## Unreleased (since $LAST_TAG)"
else
  RANGE=""
  HEADER="## All history"
fi

SUBJECTS=""
if [ -n "$RANGE" ]; then
  SUBJECTS="$(git log "$RANGE" --pretty=format:'%s')"
else
  SUBJECTS="$(git log --pretty=format:'%s')"
fi

ADDED=""; FIXED=""; CHANGED=""; REMOVED=""; OTHER=""
while IFS= read -r subject; do
  subject="$(printf '%s' "$subject" | sed 's/^[[:space:]]*//;s/[[:space:]]*$//')"
  [ -z "$subject" ] && continue
  lower="$(printf '%s' "$subject" | tr '[:upper:]' '[:lower:]')"
  line="- $subject"
  case "$lower" in
    feat*|add*|new*) ADDED="${ADDED}${line}"$'\n' ;;
    fix*|bug*) FIXED="${FIXED}${line}"$'\n' ;;
    remove*|delete*|drop*) REMOVED="${REMOVED}${line}"$'\n' ;;
    refactor*|change*|update*|improve*) CHANGED="${CHANGED}${line}"$'\n' ;;
    *) OTHER="${OTHER}${line}"$'\n' ;;
  esac
done <<< "$SUBJECTS"

{
  echo "# Changelog"
  echo ""
  echo "$HEADER"
  echo ""
  echo "### Added"
  [ -n "$ADDED" ] && printf '%s' "$ADDED" || echo "_none_"
  echo ""
  echo "### Fixed"
  [ -n "$FIXED" ] && printf '%s' "$FIXED" || echo "_none_"
  echo ""
  echo "### Changed"
  [ -n "$CHANGED" ] && printf '%s' "$CHANGED" || echo "_none_"
  echo ""
  echo "### Removed"
  [ -n "$REMOVED" ] && printf '%s' "$REMOVED" || echo "_none_"
  if [ -n "$OTHER" ]; then
    echo ""
    echo "### Other"
    printf '%s' "$OTHER"
  fi
} > "$OUTPUT"

echo "Wrote $OUTPUT"