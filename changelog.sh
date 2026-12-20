#!/usr/bin/env bash
# changelog.sh — build a CHANGELOG section from commits since the last tag.
# Categorizes by conventional-commit prefix and (optionally) appends to CHANGELOG.md.
#
# Usage:
#   bash changelog.sh              # print the section
#   bash changelog.sh --write      # prepend to CHANGELOG.md
#   RANGE=v1.2.0..HEAD bash changelog.sh   # explicit range
set -euo pipefail

range="${RANGE:-}"
if [ -z "$range" ]; then
  last_tag=$(git describe --tags --abbrev=0 2>/dev/null || true)
  if [ -n "$last_tag" ]; then range="$last_tag..HEAD"; else range="HEAD"; fi
fi

commits=$(git log --no-merges --pretty=format:'%s' ${range:+$range})
if [ -z "$commits" ]; then echo "No commits in range ${range:-HEAD}."; exit 0; fi

add=""; fix=""; chg=""; rem=""
while IFS= read -r line; do
  [ -z "$line" ] && continue
  body=$(printf '%s' "$line" | sed -E 's/^[a-zA-Z]+(\([^)]*\))?!?:[[:space:]]*//')
  case "$line" in
    feat*|add*) add+="- ${body}"$'\n' ;;
    fix*|bugfix*|hotfix*) fix+="- ${body}"$'\n' ;;
    refactor*|perf*|chore*|docs*|style*|test*|build*|ci*) chg+="- ${body}"$'\n' ;;
    remove*|revert*|deprecat*) rem+="- ${body}"$'\n' ;;
    *) chg+="- ${line}"$'\n' ;;
  esac
done <<< "$commits"

today=$(date +%F)
out="## [Unreleased] - ${today}"$'\n\n'
[ -n "$add" ] && out+="### Added"$'\n'"$add"$'\n'
[ -n "$fix" ] && out+="### Fixed"$'\n'"$fix"$'\n'
[ -n "$chg" ] && out+="### Changed"$'\n'"$chg"$'\n'
[ -n "$rem" ] && out+="### Removed"$'\n'"$rem"$'\n'

if [ "${1:-}" = "--write" ]; then
  file="CHANGELOG.md"
  [ -f "$file" ] && { printf '%s\n' "$out"; cat "$file"; } > "$file.tmp" && mv "$file.tmp" "$file" \
                  || printf '%s\n' "$out" > "$file"
  echo "Updated $file (range: $range)."
else
  printf '%s' "$out"
fi
