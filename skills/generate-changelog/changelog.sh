#!/usr/bin/env bash
# changelog.sh — generate a structured CHANGELOG.md section from git history.
#
# Usage:
#   bash changelog.sh [--update] [--tag vX.Y.Z] [--since REF]
#                     [--output FILE] [--date YYYY-MM-DD] [--dry-run]
#
# Behaviour:
#   * Default range: commits since the last git tag (all commits if no tag).
#   * Categorises Conventional Commits into Added / Fixed / Changed / Removed
#     (feat->Added, fix->Fixed, refactor/perf/style/docs/chore/...->Changed,
#      revert/remove->Removed; breaking "!" is flagged, type still decides
#      the section). Non-conventional subjects fall back to first-word rules.
#   * Default: writes a fresh CHANGELOG.md. --update: prepends the new
#     section to an existing CHANGELOG.md, preserving release history.
#   * --tag vX.Y.Z: releases that tag (previous tag..vX.Y.Z, tag's own date).
#
# Requires: git, bash. No other dependencies. Works from any subdirectory —
# it always operates on the repository root (git rev-parse --show-toplevel).
set -euo pipefail

OUTPUT="CHANGELOG.md"
UPDATE=0
DRY_RUN=0
TAG=""
SINCE=""
DATE="$(date +%F)"

while [ $# -gt 0 ]; do
  case "$1" in
    --update) UPDATE=1; shift ;;
    --dry-run) DRY_RUN=1; shift ;;
    --tag) TAG="${2:?--tag needs a value}"; shift 2 ;;
    --since) SINCE="${2:?--since needs a value}"; shift 2 ;;
    --output) OUTPUT="${2:?--output needs a value}"; shift 2 ;;
    --date) DATE="${2:?--date needs a value}"; shift 2 ;;
    -h|--help) sed -n '2,20p' "$0"; exit 0 ;;
    *) echo "changelog.sh: unknown argument: $1" >&2; exit 2 ;;
  esac
done

ROOT="$(git rev-parse --show-toplevel)"
cd "$ROOT"

# gsed-free helpers ----------------------------------------------------------
lower_first_word() { printf '%s' "$1" | tr '[:upper:]' '[:lower:]' | awk '{print $1}'; }

categorise() { # $1=subject -> prints Added|Fixed|Changed|Removed ; sets TEXT
  local subj="$1"
  local type="" breaking=""
  TEXT="$subj"
  # Conventional Commits: type(optional-scope)[!]: message
  if printf '%s' "$subj" | grep -Eq '^[A-Za-z]+(\([^)]*\))?!?:[[:space:]]+'; then
    type="$(printf '%s' "$subj" | sed -E 's/^([A-Za-z]+).*/\1/' | tr '[:upper:]' '[:lower:]')"
    case "$subj" in *'!):'*|*'!:'*) breaking="**Breaking:** " ;; esac
    TEXT="$(printf '%s' "$subj" | sed -E 's/^[A-Za-z]+(\([^)]*\))?!?:[[:space:]]+//')"
  else
    local w; w="$(lower_first_word "$subj")"
    case "$w" in
      add|adds|added|new|introduce|introduces|implement|implements) type="feat" ;;
      fix|fixes|fixed|bug|bugfix|patch|resolve|resolves) type="fix" ;;
      remove|removes|removed|delete|deletes|drop|drops|deprecate|deprecates) type="remove" ;;
      revert|reverts) type="revert" ;;
      *) type="other" ;;
    esac
  fi
  case "$type" in
    feat) SECTION="Added" ;;
    fix) SECTION="Fixed" ;;
    revert|remove) SECTION="Removed" ;;
    *) SECTION="Changed" ;;
  esac
  TEXT="${breaking}${TEXT}"
}

# Range + version label ------------------------------------------------------
previous_tag() { # last tag reachable from $1 (or HEAD), excluding $2 if given
  if [ -n "${2:-}" ]; then
    git describe --tags --abbrev=0 --exclude "$2" "$1" 2>/dev/null || true
  else
    git describe --tags --abbrev=0 "$1" 2>/dev/null || true
  fi
}

VERSION_LABEL="Unreleased"
RANGE="HEAD"
if [ -n "$TAG" ]; then
  git rev-parse -q --verify "refs/tags/$TAG" >/dev/null \
    || { echo "changelog.sh: tag not found: $TAG" >&2; exit 1; }
  PREV="$(previous_tag "$TAG" "$TAG")"
  [ -n "$SINCE" ] && PREV="$SINCE"
  RANGE="${PREV:+$PREV..}$TAG"
  VERSION_LABEL="${TAG#v}"
  DATE="$(git log -1 --format=%cs "$TAG")"
elif [ -n "$SINCE" ]; then
  RANGE="$SINCE..HEAD"
else
  LAST="$(previous_tag HEAD)"
  RANGE="${LAST:+$LAST..}HEAD"
fi

# Collect commits (subject + short hash), newest first as git log emits.
ADDED="" FIXED="" CHANGED="" REMOVED=""
COUNT=0
while IFS=$'\t' read -r hash subj || [ -n "${hash:-}" ]; do
  [ -n "$subj" ] || continue
  COUNT=$((COUNT + 1))
  categorise "$subj"
  local_line="- $TEXT (\`$hash\`)"
  case "$SECTION" in
    Added)   [ -n "$ADDED" ] && ADDED+=$'\n'; ADDED+="$local_line" ;;
    Fixed)   [ -n "$FIXED" ] && FIXED+=$'\n'; FIXED+="$local_line" ;;
    Changed) [ -n "$CHANGED" ] && CHANGED+=$'\n'; CHANGED+="$local_line" ;;
    Removed) [ -n "$REMOVED" ] && REMOVED+=$'\n'; REMOVED+="$local_line" ;;
  esac
done < <(git log "$RANGE" --pretty=format:'%h%x09%s' 2>/dev/null || true)

# Render section -------------------------------------------------------------
SECTION_FILE="$(mktemp)"
trap 'rm -f "$SECTION_FILE"' EXIT
{
  if [ "$VERSION_LABEL" = "Unreleased" ]; then
    printf '## [Unreleased] - %s\n' "$DATE"
  else
    printf '## [%s] - %s\n' "$VERSION_LABEL" "$DATE"
  fi
  printf '\n'
  if [ "$COUNT" -eq 0 ]; then
    printf '_No changes in this range._\n'
  fi
  emit_section() { if [ -n "$2" ]; then printf '### %s\n\n%s\n\n' "$1" "$2"; fi; }
  emit_section "Added" "$ADDED"
  emit_section "Fixed" "$FIXED"
  emit_section "Changed" "$CHANGED"
  emit_section "Removed" "$REMOVED"
} > "$SECTION_FILE"

if [ "$DRY_RUN" -eq 1 ]; then
  cat "$SECTION_FILE"; exit 0
fi

# Emit file --------------------------------------------------------------------
case "$OUTPUT" in /*) OUT_PATH="$OUTPUT" ;; *) OUT_PATH="$ROOT/$OUTPUT" ;; esac

if [ "$UPDATE" -eq 1 ] && [ -f "$OUT_PATH" ]; then
  TMP="$(mktemp)"; trap 'rm -f "$SECTION_FILE" "$TMP"' EXIT
  awk -v new="$SECTION_FILE" '
    BEGIN { done = 0 }
    /^## \[/ { if (!done) { while ((getline l < new) > 0) print l; done = 1 } }
    { print }
    END { if (!done) { while ((getline l < new) > 0) print l } }
  ' "$OUT_PATH" > "$TMP"
  mv "$TMP" "$OUT_PATH"
else
  {
    printf '# Changelog\n\n'
    printf 'All notable changes to this project will be documented in this file.\n\n'
    cat "$SECTION_FILE"
  } > "$OUT_PATH"
fi

echo "changelog.sh: wrote $OUT_PATH ($COUNT commit(s) in range: $RANGE)" >&2
