#!/usr/bin/env bash
# Generate CHANGELOG.md from git history since the latest tag.
set -euo pipefail

OUT="${1:-CHANGELOG.md}"
REPO_ROOT="${REPO_ROOT:-$(git rev-parse --show-toplevel 2>/dev/null || pwd)}"
cd "$REPO_ROOT"

if ! git rev-parse --git-dir >/dev/null 2>&1; then
  echo "Not a git repository: $REPO_ROOT" >&2
  exit 1
fi

LAST_TAG=""
if git describe --tags --abbrev=0 >/dev/null 2>&1; then
  LAST_TAG="$(git describe --tags --abbrev=0)"
  RANGE="${LAST_TAG}..HEAD"
else
  RANGE="HEAD"
fi

PROJECT_NAME="$(basename "$REPO_ROOT")"
DATE="$(date -u +%Y-%m-%d)"

added=()
fixed=()
changed=()
removed=()
other=()

commits=()
while IFS= read -r line || [[ -n "${line:-}" ]]; do
  [[ -n "$line" ]] && commits+=("$line")
done < <(git log "$RANGE" --pretty=format:'%s%n' 2>/dev/null || true)

categorize() {
  local subject="$1"
  local lower
  lower="$(echo "$subject" | tr '[:upper:]' '[:lower:]')"

  if [[ "$lower" =~ ^(feat|feature)(\(.+\))?: ]]; then
    added+=("$subject")
  elif [[ "$lower" =~ ^fix(\(.+\))?: ]]; then
    fixed+=("$subject")
  elif [[ "$lower" =~ ^(chore|docs|refactor|perf|test|ci|build)(\(.+\))?: ]]; then
    changed+=("$subject")
  elif [[ "$lower" =~ ^(remove|drop|delete)(\(.+\))?: ]] || [[ "$lower" == remove* ]]; then
    removed+=("$subject")
  elif [[ "$lower" == fix* ]] || [[ "$lower" == *" fix "* ]]; then
    fixed+=("$subject")
  elif [[ "$lower" == add* ]] || [[ "$lower" == *" add "* ]]; then
    added+=("$subject")
  else
    other+=("$subject")
  fi
}

if [[ ${#commits[@]} -gt 0 ]]; then
  for s in "${commits[@]}"; do
    [[ -z "$s" ]] && continue
    categorize "$s"
  done
fi

section() {
  local title="$1"
  shift
  [[ $# -eq 0 ]] && return 0
  echo "### $title"
  echo ""
  while [[ $# -gt 0 ]]; do
    echo "- $1"
    shift
  done
  echo ""
}

{
  echo "# Changelog"
  echo ""
  echo "## [Unreleased] - $DATE"
  echo ""
  if [[ -n "$LAST_TAG" ]]; then
    echo "_Commits since tag \`$LAST_TAG\`._"
    echo ""
  fi
  [[ ${#added[@]} -gt 0 ]] && section "Added" "${added[@]}"
  [[ ${#fixed[@]} -gt 0 ]] && section "Fixed" "${fixed[@]}"
  [[ ${#changed[@]} -gt 0 ]] && section "Changed" "${changed[@]}"
  [[ ${#removed[@]} -gt 0 ]] && section "Removed" "${removed[@]}"
  [[ ${#other[@]} -gt 0 ]] && section "Other" "${other[@]}"
} >"$OUT"

ncommits=${#commits[@]}
echo "Wrote $OUT ($(wc -l <"$OUT" | tr -d ' ') lines, ${ncommits} commits)"