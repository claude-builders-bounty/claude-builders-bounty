#!/usr/bin/env bash
# generate-changelog: Produce CHANGELOG.md from git history
# Usage: changelog.sh [--since TAG] [--until DATE] [--stdout]

SINCE_TAG=""
UNTIL_DATE=""
STDOUT_ONLY=false

while [[ $# -gt 0 ]]; do
  case "$1" in
    --since) SINCE_TAG="$2"; shift 2 ;;
    --until) UNTIL_DATE="$2"; shift 2 ;;
    --stdout) STDOUT_ONLY=true; shift ;;
    *) echo "Unknown arg: $1"; exit 1 ;;
  esac
done

# --- Find base ref ---
if [[ -n "$SINCE_TAG" ]]; then
  BASE_REF="$SINCE_TAG"
else
  BASE_REF=$(git describe --tags --abbrev=0 2>/dev/null || echo "")
  if [[ -z "$BASE_REF" ]]; then
    BASE_REF=$(git rev-list --max-parents=0 HEAD)
  fi
fi

classify() {
  local msg="$(echo "$1" | tr '[:upper:]' '[:lower:]')"
  case "$msg" in
    feat\:*|feature\:*|add\:*)   echo "Added" ;;
    fix\:*|bugfix\:*|hotfix\:*|patch\:*) echo "Fixed" ;;
    remove\:*|delete\:*|rm\:*)     echo "Removed" ;;
    break\:*|breaking\:*)          echo "Removed" ;;
    refactor\:*|restructure\:*)   echo "Changed" ;;
    perf\:*|performance\:*|optimize\:*) echo "Changed" ;;
    docs\:*|doc\:*|readme\:*)     echo "Changed" ;;
    style\:*|format\:*|lint\:*)   echo "Changed" ;;
    test\:*|testing\:*|spec\:*)   echo "Fixed" ;;
    chore\:*|build\:*|ci\:*|deps\:*|release\:*) echo "Changed" ;;
    security\:*|sec\:*|cve\:*)    echo "Fixed" ;;
    *)                             echo "Changed" ;;
  esac
}

extract_ref() {
  echo "${1:-}" | grep -oE '#\d+' | tail -1 || true
}

# --- Collect commits ---
TMPFILE="/tmp/changelog-input-$$"
LOG_ARGS=(log --no-merges "${BASE_REF}..HEAD")
[[ -n "$UNTIL_DATE" ]] && LOG_ARGS+=(--until="$UNTIL_DATE")
git "${LOG_ARGS[@]}" --pretty='===COMMIT===|%s|%b' > "$TMPFILE" 2>/dev/null || true

ADDED_LIST=()
FIXED_LIST=()
CHANGED_LIST=()
REMOVED_LIST=()
TOTAL=0

while IFS= read -r raw_line || [[ -n "$raw_line" ]]; do
  # Format: ===COMMIT===|subject|body
  [[ -z "$raw_line" ]] && continue
  
  # Extract subject (between first and second |)
  rest="${raw_line#*=|}"
  subject="${rest%%|*}"
  
  category=$(classify "$subject")
  ref=$(extract_ref "$raw_line")
  
  if [[ -n "$ref" ]]; then
    line="- ${subject} ${ref}"
  else
    line="- ${subject}"
  fi
  
  case "$category" in
    Added)   ADDED_LIST+=("$line") ;;
    Fixed)   FIXED_LIST+=("$line") ;;
    Changed) CHANGED_LIST+=("$line") ;;
    Removed) REMOVED_LIST+=("$line") ;;
  esac
  TOTAL=$((TOTAL + 1))
done < "$TMPFILE"

rm -f "$TMPFILE"

if [[ $TOTAL -eq 0 ]]; then
  echo "No commits found since ${BASE_REF}."
  exit 0
fi

# --- Write output ---
OUTFILE="/tmp/changelog-output-$$.txt"
{
  echo "# Changelog"
  echo ""
  echo "All notable changes to this project will be documented in this file."
  echo ""
  echo "## [Unreleased]"
  echo ""
  
  emit_section() {
    local name="$1"
    shift
    if [[ ${#@} -gt 0 ]]; then
      echo "### ${name}"
      echo ""
      printf '%s\n' "$@"
      echo ""
    fi
  }
  
  emit_section "Added" "${ADDED_LIST[@]+${ADDED_LIST[@]}}"
  emit_section "Fixed" "${FIXED_LIST[@]+${FIXED_LIST[@]}}"
  emit_section "Changed" "${CHANGED_LIST[@]+${CHANGED_LIST[@]}}"
  emit_section "Removed" "${REMOVED_LIST[@]+${REMOVED_LIST[@]}}"
} > "$OUTFILE"

if [[ "$STDOUT_ONLY" == true ]]; then
  cat "$OUTFILE"
else
  cp "$OUTFILE" CHANGELOG.md
  echo "✅ CHANGELOG.md generated (${TOTAL} commits since ${BASE_REF})"
fi

rm -f "$OUTFILE"
