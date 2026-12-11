#!/usr/bin/env bash
#
# changelog.sh - Generate a structured CHANGELOG.md from git history.
#
# Bounty: claude-builders-bounty#1 ($50)
# Fetches commits since the last git tag, auto-categorises them into
# Added / Fixed / Changed / Removed, and writes a Keep-a-Changelog style
# CHANGELOG.md. Works via bash changelog.sh or as a Claude Code skill.
# Compatible with bash 3.2+ (macOS default) and bash 4+ (Linux).
#
# Usage:
#   bash changelog.sh                # writes CHANGELOG.md in the repo root
#   bash changelog.sh -o OUT.md      # write to a specific file
#   bash changelog.sh --since TAG    # start from a specific tag/rev
#   bash changelog.sh --stdout       # print to stdout instead of a file
#
# Exit codes: 0 ok, 1 error, 2 usage.

set -eu

OUT_FILE="CHANGELOG.md"
SINCE_REF=""
TO_STDOUT=0

while [ $# -gt 0 ]; do
  case "$1" in
    -o|--output)  OUT_FILE="$2"; shift 2 ;;
    --since)      SINCE_REF="$2"; shift 2 ;;
    --stdout)     TO_STDOUT=1; shift ;;
    -h|--help)
      echo "Usage: bash changelog.sh [-o OUT] [--since TAG] [--stdout]"
      exit 0 ;;
    *)
      echo "changelog.sh: unknown option $1 (try --help)" >&2
      exit 2 ;;
  esac
done

die() { echo "changelog.sh: $1" >&2; exit 1; }
have() { command -v "$1" >/dev/null 2>&1; }

RANGE=""
RANGE_LABEL=""
FIRST_TAG=""
if [ -n "$SINCE_REF" ]; then
  git rev-parse --verify "$SINCE_REF" >/dev/null 2>&1 || die "ref $SINCE_REF not found"
  RANGE="$SINCE_REF..HEAD"
  RANGE_LABEL="$SINCE_REF..HEAD"
else
  LAST_TAG="$(git describe --tags --abbrev=0 2>/dev/null || true)"
  if [ -n "$LAST_TAG" ]; then
    RANGE="$LAST_TAG..HEAD"
    RANGE_LABEL="$LAST_TAG..HEAD"
    FIRST_TAG="$LAST_TAG"
  else
    RANGE="HEAD"
    RANGE_LABEL="initial history"
  fi
fi

categorise() {
  _lower="$(printf '%s' "$1" | tr 'A-Z' 'a-z')"
  case "$_lower" in
    feat*|add*)            printf 'Added' ;;
    fix*|patch*)           printf 'Fixed' ;;
    remove*|delete*|drop*) printf 'Removed' ;;
    refactor*|perf*|style*|chore*|update*|change*|improve*) printf 'Changed' ;;
    *)
      if   printf '%s' "$_lower" | grep -qE '(^|[^a-z])(add|added|introduce|introduced|new)([^a-z]|$)'; then printf 'Added'
      elif printf '%s' "$_lower" | grep -qE '(^|[^a-z])(fix|fixed|fixes|resolve|resolved|patch|bug)([^a-z]|$)'; then printf 'Fixed'
      elif printf '%s' "$_lower" | grep -qE '(remov|delet|drop|deprecated)'; then printf 'Removed'
      else printf 'Changed'
      fi ;;
  esac
}

have git || die "git is required but not found"
git rev-parse --git-dir >/dev/null 2>&1 || die "not inside a git repository"

if [ "$RANGE" = "HEAD" ]; then
  COMMITS="$(git log --no-merges --pretty=format:'%h|%s' HEAD)"
else
  COMMITS="$(git log --no-merges --pretty=format:'%h|%s' "$RANGE")"
fi

if [ -z "$COMMITS" ]; then
  echo "changelog.sh: no commits in range $RANGE_LABEL" >&2
  exit 0
fi

RELEASE_DATE="$(date +%Y-%m-%d)"
if [ -n "$FIRST_TAG" ]; then
  HEADER_TITLE="## [Unreleased] - $RELEASE_DATE"
  HEADER_SUB="Changes since tag $FIRST_TAG."
else
  HEADER_TITLE="## [Initial release] - $RELEASE_DATE"
  HEADER_SUB="Full project history."
fi

TMP_ADDED="$(mktemp)"
TMP_FIXED="$(mktemp)"
TMP_CHANGED="$(mktemp)"
TMP_REMOVED="$(mktemp)"
trap 'rm -f "$TMP_ADDED" "$TMP_FIXED" "$TMP_CHANGED" "$TMP_REMOVED"' EXIT

while IFS='|' read -r hash subject; do
  [ -z "$hash" ] && continue
  _cat="$(categorise "$subject")"
  _clean="$(printf '%s' "$subject" | sed -E 's/^[a-zA-Z]+\([^)]*\)!?:[[:space:]]*//; s/^[a-zA-Z]+!:?[[:space:]]*//')"
  [ -z "$_clean" ] && _clean="$subject"
  _line="- $_clean ($hash)"
  case "$_cat" in
    Added)   printf '%s\n' "$_line" >> "$TMP_ADDED" ;;
    Fixed)   printf '%s\n' "$_line" >> "$TMP_FIXED" ;;
    Removed) printf '%s\n' "$_line" >> "$TMP_REMOVED" ;;
    *)       printf '%s\n' "$_line" >> "$TMP_CHANGED" ;;
  esac
done <<EOF
$COMMITS
EOF

COUNT=$(( $(wc -l < "$TMP_ADDED" | tr -d ' ') + $(wc -l < "$TMP_FIXED" | tr -d ' ') + $(wc -l < "$TMP_CHANGED" | tr -d ' ') + $(wc -l < "$TMP_REMOVED" | tr -d ' ') ))

emit_section() {
  _title="$1"
  _file="$2"
  if [ -s "$_file" ]; then
    printf '### %s\n\n' "$_title"
    cat "$_file"
    printf '\n'
  fi
}

OUT_TMP="$(mktemp)"
{
  printf '%s\n\n' "$HEADER_TITLE"
  printf '%s\n\n' "$HEADER_SUB"
  emit_section "Added"   "$TMP_ADDED"
  emit_section "Fixed"   "$TMP_FIXED"
  emit_section "Changed" "$TMP_CHANGED"
  emit_section "Removed" "$TMP_REMOVED"
} > "$OUT_TMP"

if [ "$TO_STDOUT" -eq 1 ]; then
  cat "$OUT_TMP"
  rm -f "$OUT_TMP"
else
  mv "$OUT_TMP" "$OUT_FILE"
  echo "changelog.sh: wrote $COUNT commit(s) to $OUT_FILE ($RANGE_LABEL)"
fi
