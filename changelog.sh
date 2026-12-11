#!/usr/bin/env bash
# generate-changelog — build a structured CHANGELOG.md from git history.
#
# Usage:
#   bash changelog.sh [--output FILE] [--range RANGE]
#
#   --output FILE   Path of the CHANGELOG file to write (default: CHANGELOG.md)
#   --range RANGE   Explicit git range (e.g. "v1.2.0..HEAD"). When omitted,
#                   the range is derived automatically: commits since the last
#                   git tag, or all commits when the repo has no tags.
#
# Behaviour (see skills/generate-changelog/SKILL.md for the full spec):
#   - Range: `git describe --tags --abbrev=0`, falling back to the first
#     commit (`git rev-list --max-parents=0 HEAD`) when there are no tags.
#   - Merge commits are excluded (`--no-merges`).
#   - Commits are categorised into Added / Fixed / Changed / Removed using
#     conventional-commit prefixes first, then a keyword fallback on the
#     subject line. Every commit lands in exactly one category, so nothing
#     is silently dropped.
#   - Output is idempotent: the generated section lives between
#     <!-- changelog:start --> and <!-- changelog:end --> markers, so
#     re-running the script updates the section instead of duplicating it.
#
# Dependencies: git, bash 4+, standard Unix tools only. No network access.

set -euo pipefail

OUTPUT="CHANGELOG.md"
RANGE=""

while [ $# -gt 0 ]; do
  case "$1" in
    --output)
      OUTPUT="$2"; shift 2 ;;
    --range)
      RANGE="$2"; shift 2 ;;
    -h|--help)
      sed -n '2,20p' "$0"; exit 0 ;;
    *)
      echo "Unknown argument: $1" >&2
      echo "Usage: bash changelog.sh [--output FILE] [--range RANGE]" >&2
      exit 1 ;;
  esac
done

# --- Preconditions -----------------------------------------------------------
if ! git rev-parse --git-dir >/dev/null 2>&1; then
  echo "Error: not inside a git repository." >&2
  exit 1
fi

if ! git rev-parse --verify HEAD >/dev/null 2>&1; then
  echo "Error: repository has no commits yet." >&2
  exit 1
fi

# --- Determine the range -----------------------------------------------------
# Last reachable tag; fails on a repo with no tags, so fall back to the
# first commit (the root commit) and use the whole history.
if [ -z "$RANGE" ]; then
  if LAST_TAG=$(git describe --tags --abbrev=0 2>/dev/null); then
    RANGE="${LAST_TAG}..HEAD"
    SINCE_LABEL="$LAST_TAG"
  else
    FIRST_COMMIT=$(git rev-list --max-parents=0 HEAD | head -n 1)
    RANGE="HEAD"
    SINCE_LABEL="first commit ${FIRST_COMMIT:0:7}"
  fi
else
  SINCE_LABEL="$RANGE"
fi

# --- Categorise one commit subject -------------------------------------------
# Prints the category for a subject line. Conventional-commit prefix wins;
# a keyword fallback covers repos that do not use conventional commits.
# Unmatched subjects fall through to "Changed", so no commit is dropped.
categorise() {
  local subject="$1"
  local lower
  lower=$(printf '%s' "$subject" | tr '[:upper:]' '[:lower:]')
  local prefix=""
  if [[ "$lower" =~ ^([a-z]+)(\(.+\))?!?: ]]; then
    prefix="${BASH_REMATCH[1]}"
  fi

  # Breaking changes and removals are listed under Removed.
  if [[ "$lower" == *"breaking change"* ]] || [[ "$lower" =~ ^[a-z]+(\(.+\))?!: ]]; then
    echo "Removed"
    return
  fi

  case "$prefix" in
    feat)     echo "Added"; return ;;
    fix)      echo "Fixed"; return ;;
    remove|deprecate|drop) echo "Removed"; return ;;
    refactor|perf|chore|docs|style|test|build|ci|revert) echo "Changed"; return ;;
  esac

  # Keyword fallback for non-conventional subjects. "Update / upgrade /
  # improve" is checked first so "Update README with new screenshots"
  # lands in Changed instead of matching the "new" in Added.
  if [[ "$lower" =~ (updat|upgrad|improv|requir|bump|migrat) ]]; then
    echo "Changed"; return
  fi
  if [[ "$lower" =~ (add|new|introduc|implement|support|feature) ]]; then
    echo "Added"; return
  fi
  if [[ "$lower" =~ (fix|bug|patch|resolve|correct) ]]; then
    echo "Fixed"; return
  fi
  if [[ "$lower" =~ (remov|delet|drop|deprecat|discard) ]]; then
    echo "Removed"; return
  fi
  echo "Changed"
}

# --- Collect commits ---------------------------------------------------------
# --no-merges keeps squash-merge PR titles from duplicating real entries.
declare -a ADDED=() FIXED=() CHANGED=() REMOVED=()

# The `|| [ -n "$subject" ]` keeps the final line, which git log emits
# without a trailing newline (a plain `while read` would drop it).
while IFS='|' read -r subject hash || [ -n "$subject" ]; do
  [ -z "$subject" ] && continue
  case "$(categorise "$subject")" in
    Added)   ADDED+=("- $subject ($hash)") ;;
    Fixed)   FIXED+=("- $subject ($hash)") ;;
    Removed) REMOVED+=("- $subject ($hash)") ;;
    *)       CHANGED+=("- $subject ($hash)") ;;
  esac
done < <(git log "$RANGE" --no-merges --pretty=format:'%s|%h')

TOTAL=$((${#ADDED[@]} + ${#FIXED[@]} + ${#CHANGED[@]} + ${#REMOVED[@]}))
DATE=$(date +%Y-%m-%d)

# --- Build the generated section ---------------------------------------------
SECTION_FILE=$(mktemp)
{
  echo "## [Unreleased] - $DATE"
  echo ""
  echo "_Changes since $SINCE_LABEL ($TOTAL commit(s), merge commits excluded)._"
  echo ""
  for group in Added Fixed Changed Removed; do
    case "$group" in
      Added)   entries=("${ADDED[@]}") ;;
      Fixed)   entries=("${FIXED[@]}") ;;
      Changed) entries=("${CHANGED[@]}") ;;
      Removed) entries=("${REMOVED[@]}") ;;
    esac
    if [ "${#entries[@]}" -gt 0 ]; then
      echo "### $group"
      echo ""
      printf '%s\n' "${entries[@]}"
      echo ""
    fi
  done
  if [ "$TOTAL" -eq 0 ]; then
    echo "No changes since $SINCE_LABEL."
    echo ""
  fi
} > "$SECTION_FILE"

# --- Write idempotently ------------------------------------------------------
# If the file already has our markers, replace only the section between
# them. Otherwise create the file (keeping any existing content above the
# markers) with a header and the generated section.
if [ -f "$OUTPUT" ] && grep -q '<!-- changelog:start -->' "$OUTPUT"; then
  BEFORE=$(mktemp); AFTER=$(mktemp)
  awk '/<!-- changelog:start -->/{exit} {print}' "$OUTPUT" > "$BEFORE"
  awk 'found{print} /<!-- changelog:end -->/{found=1}' "$OUTPUT" > "$AFTER"
  {
    cat "$BEFORE"
    echo "<!-- changelog:start -->"
    cat "$SECTION_FILE"
    echo "<!-- changelog:end -->"
    cat "$AFTER"
  } > "${OUTPUT}.tmp"
  mv "${OUTPUT}.tmp" "$OUTPUT"
else
  {
    echo "# Changelog"
    echo ""
    echo "All notable changes to this project are documented in this file."
    echo ""
    echo "<!-- changelog:start -->"
    cat "$SECTION_FILE"
    echo "<!-- changelog:end -->"
    echo ""
  } > "$OUTPUT"
fi

rm -f "$SECTION_FILE"
echo "Wrote $TOTAL commit(s) since $SINCE_LABEL to $OUTPUT"
echo "  Added: ${#ADDED[@]}, Fixed: ${#FIXED[@]}, Changed: ${#CHANGED[@]}, Removed: ${#REMOVED[@]}"
