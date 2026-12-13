#!/usr/bin/env bash
#
# changelog.sh — Generate a structured CHANGELOG.md from git history.
#
# Reads commits since the most recent git tag (or the whole history when no
# tag exists), auto-categorizes them by Conventional-Commit style prefixes,
# and writes a Keep-a-Changelog formatted CHANGELOG.md.
#
# Usage:
#   bash changelog.sh                 # write CHANGELOG.md in current repo
#   bash changelog.sh -o OUT.md       # write to a specific file
#   bash changelog.sh --since v1.2.0  # override the starting point
#   bash changelog.sh --stdout        # print instead of writing a file
#
# Requires: git, and (optionally) jq is NOT needed.

set -euo pipefail

OUTPUT_FILE="CHANGELOG.md"
SINCE=""
TO_STDOUT=0
VERSION_OVERRIDE=""

# ---- Parse arguments -------------------------------------------------------
while [[ $# -gt 0 ]]; do
  case "$1" in
    -o|--output)   OUTPUT_FILE="$2"; shift 2 ;;
    --since)       SINCE="$2"; shift 2 ;;
    --stdout)      TO_STDOUT=1; shift ;;
    -v|--version)  VERSION_OVERRIDE="$2"; shift 2 ;;
    -h|--help)
      grep -E '^#( |$)' "$0" | sed 's/^# \{0,1\}//'
      exit 0 ;;
    *) echo "Unknown option: $1" >&2; exit 1 ;;
  esac
done

# ---- Guard: must be inside a git repository ---------------------------------
if ! git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  echo "error: not inside a git repository" >&2
  exit 1
fi

# ---- Determine the commit range ---------------------------------------------
# Prefer an explicit --since, then the latest reachable tag, else full history.
if [[ -n "$SINCE" ]]; then
  RANGE="$SINCE..HEAD"
  RANGE_LABEL="$SINCE"
else
  LATEST_TAG="$(git describe --tags --abbrev=0 2>/dev/null || true)"
  if [[ -n "$LATEST_TAG" ]]; then
    RANGE="${LATEST_TAG}..HEAD"
    RANGE_LABEL="$LATEST_TAG"
  else
    RANGE="HEAD"
    RANGE_LABEL="the beginning of time"
  fi
fi

# Version label for the new changelog entry.
if [[ -n "$VERSION_OVERRIDE" ]]; then
  VERSION="$VERSION_OVERRIDE"
elif [[ -n "$SINCE" || -n "${LATEST_TAG:-}" ]]; then
  VERSION="Unreleased"
else
  VERSION="Unreleased"
fi

TODAY="$(date +%Y-%m-%d)"

# ---- Categorize commits ------------------------------------------------------
# Each category is a bash array. We read "subject|hash" lines from git.
declare -a ADDED FIXED CHANGED REMOVED
ADDED=(); FIXED=(); CHANGED=(); REMOVED=()

# Normalize a conventional-commit prefix to one of the four categories.
categorize() {
  local subject="$1"
  local lower
  lower="$(printf '%s' "$subject" | tr '[:upper:]' '[:lower:]')"

  # Strip a leading type prefix like "feat:", "fix(scope):", etc.
  case "$lower" in
    feat*|feature*)        echo "Added" ;;
    add*)                  echo "Added" ;;
    fix*|bugfix*|hotfix*)  echo "Fixed" ;;
    refactor*|perf*|style*|docs*|chore*|test*|build*|ci*|update*|improve*)
                           echo "Changed" ;;
    remove*|delete*|drop*|deprecate*)
                           echo "Removed" ;;
    *)
      # Fall back to keyword sniffing when there is no conventional prefix.
      if   printf '%s' "$lower" | grep -qE '\b(add|new|introduce|support)\b'; then echo "Added"
      elif printf '%s' "$lower" | grep -qE '\b(fix|repair|resolve|patch)\b';     then echo "Fixed"
      elif printf '%s' "$lower" | grep -qE '\b(remove|delete|drop|retire)\b';    then echo "Removed"
      else echo "Changed"
      fi ;;
  esac
}

# Collect commits. Use a NUL-safe separator so subjects with | survive.
if git rev-parse --verify HEAD >/dev/null 2>&1; then
  if [[ "$RANGE" == "HEAD" ]]; then
    COMMITS="$(git log --pretty=format:'%s%x1f%h' HEAD)"
  else
    COMMITS="$(git log --pretty=format:'%s%x1f%h' "$RANGE")"
  fi
else
  # Empty repository: no commits yet.
  COMMITS=""
fi

if [[ -z "$COMMITS" ]]; then
  echo "No commits found in range: $RANGE" >&2
fi

while IFS= read -r line; do
  [[ -z "$line" ]] && continue
  subject="${line%%$'\x1f'*}"
  hash="${line##*$'\x1f'}"
  # Detect breaking-change marker (!) or BREAKING in the body footer.
  if printf '%s' "$subject" | grep -qE '^[a-z]+(\([^)]*\))?!:' \
     || printf '%s' "$subject" | grep -qi 'breaking'; then
    CHANGED+=("$subject ($hash) [BREAKING]")
    continue
  fi
  case "$(categorize "$subject")" in
    Added)   ADDED+=("$subject ($hash)") ;;
    Fixed)   FIXED+=("$subject ($hash)") ;;
    Removed) REMOVED+=("$subject ($hash)") ;;
    *)       CHANGED+=("$subject ($hash)") ;;
  esac
done <<< "$COMMITS"

# ---- Render the changelog ---------------------------------------------------
render_section() {
  local title="$1"; shift
  local items=("$@")
  if [[ ${#items[@]} -gt 0 ]]; then
    printf '### %s\n\n' "$title"
    local item
    for item in "${items[@]}"; do
      printf -- '- %s\n' "$item"
    done
    printf '\n'
  fi
}

emit() {
  printf '# Changelog\n\n'
  printf 'All notable changes to this project will be documented in this file.\n\n'
  printf 'The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),\n'
  printf 'and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).\n\n'
  printf '## [%s] - %s\n\n' "$VERSION" "$TODAY"
  printf '_Changes since %s._\n\n' "$RANGE_LABEL"
  render_section "Added"   "${ADDED[@]}"
  render_section "Changed" "${CHANGED[@]}"
  render_section "Fixed"   "${FIXED[@]}"
  render_section "Removed" "${REMOVED[@]}"
  # Warn if nothing landed in any category.
  if [[ ${#ADDED[@]} -eq 0 && ${#FIXED[@]} -eq 0 && ${#CHANGED[@]} -eq 0 && ${#REMOVED[@]} -eq 0 ]]; then
    printf '_No categorized changes detected._\n'
  fi
}

if [[ $TO_STDOUT -eq 1 ]]; then
  emit
else
  emit > "$OUTPUT_FILE"
  echo "Wrote $OUTPUT_FILE ($(git rev-list --count $RANGE 2>/dev/null || echo 0) commits since $RANGE_LABEL)" >&2
fi
