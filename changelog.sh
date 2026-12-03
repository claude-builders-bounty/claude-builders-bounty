#!/usr/bin/env bash
#
# changelog.sh — generate a structured CHANGELOG.md from git history.
#
# Usage:
#   bash changelog.sh [output-file]
#
#   Fetches commits since the last git tag (or all commits if none) and
#   auto-categorizes each into Added / Changed / Fixed / Removed based on the
#   conventional-commit scope and common keywords. Writes a formatted
#   CHANGELOG.md (default: ./CHANGELOG.md).
#
set -euo pipefail

OUT="${1:-CHANGELOG.md}"
REPO_DIR="$(git rev-parse --show-toplevel 2>/dev/null || { echo "not a git repo" >&2; exit 1; })"
cd "$REPO_DIR"

# Last tag (by version order); empty if none.
LAST_TAG="$(git describe --tags --abbrev=0 2>/dev/null || true)"
if [ -n "$LAST_TAG" ]; then
  RANGE="${LAST_TAG}..HEAD"
  RANGE_LABEL="since ${LAST_TAG}"
else
  RANGE="HEAD"
  RANGE_LABEL="initial (all commits)"
fi

NOW="$(date -u +%Y-%m-%d)"
VERSION="${LAST_TAG:-0.0.0}"
[ "$VERSION" = "0.0.0.0" ] && VERSION="0.0.0"

# Categorize a commit message.
classify() {
  local msg="$1"
  local type
  type="$(printf '%s' "$msg" | grep -oiE '^[a-zA-Z]+(\(.*\))?!?:' | sed -E 's/[(].*//; s/!?:$//' | tr '[:upper:]' '[:lower:]')"
  case "$type" in
    feat|feature) echo "Added" ;;
    fix|bugfix|hotfix|patch) echo "Fixed" ;;
    perf|refactor|style|improve|change|update|chore) echo "Changed" ;;
    remove|deprecate|deprecation) echo "Removed" ;;
    *)
      # keyword fallback when not a conventional commit
      if printf '%s' "$msg" | grep -qiE '\b(add|new|implement|introduc)\b'; then echo "Added"
      elif printf '%s' "$msg" | grep -qiE '\b(fix|bug|resolve|patch|correct)\b'; then echo "Fixed"
      elif printf '%s' "$msg" | grep -qiE '\b(remove|deprecat|drop|eliminate)\b'; then echo "Removed"
      else echo "Changed"; fi
      ;;
  esac
}

TMP="$(mktemp)"
trap 'rm -f "$TMP"' EXIT
: > "$TMP"

while IFS= read -r line; do
  [ -z "$line" ] && continue
  # line format: <hash>|||<subject>
  hash="${line%%|||*}"
  subject="${line#*|||}"
  cat="$(classify "$subject")"
  printf '%s\t%s\t%s\n' "$cat" "$hash" "$subject" >> "$TMP"
done < <(git log --pretty=format:'%h|||%s' "$RANGE" 2>/dev/null)

emit_section() {
  local title="$1"
  local body
  body="$(awk -F'\t' -v c="$title" '$1==c {printf("- %s ([%s])\n", $3, substr($2,1,7))}' "$TMP")"
  if [ -n "$body" ]; then
    printf '### %s\n\n%s\n' "$title" "$body"
  fi
}

{
  printf '# Changelog\n\n'
  printf 'All notable changes to this project are documented in this file.\n\n'
  printf '## %s (%s) — %s\n\n' "$VERSION" "$NOW" "$RANGE_LABEL"
  emit_section "Added"
  emit_section "Changed"
  emit_section "Fixed"
  emit_section "Removed"
} > "$OUT"

echo "Wrote $OUT ($RANGE_LABEL)"
cat "$OUT"
