#!/usr/bin/env bash
# changelog.sh — generate a structured CHANGELOG section from git history.
#
# Usage:
#   ./scripts/changelog.sh [--from <ref>] [--to <ref>] [--version <name>]
#                          [--output <file>] [--repo-url <url>]
#
# Defaults: --from = latest tag reachable from --to (or the root commit),
#           --to = HEAD, --version = Unreleased, output = stdout.
# Commits are grouped by Conventional Commits type; `!` or a
# `BREAKING CHANGE:` footer puts a commit under Breaking Changes.
set -euo pipefail

FROM=""; TO="HEAD"; VERSION="Unreleased"; OUTPUT=""; REPO_URL=""
while [ $# -gt 0 ]; do
  case "$1" in
    --from) FROM="$2"; shift 2 ;;
    --to) TO="$2"; shift 2 ;;
    --version) VERSION="$2"; shift 2 ;;
    --output) OUTPUT="$2"; shift 2 ;;
    --repo-url) REPO_URL="${2%/}"; shift 2 ;;
    -h|--help) sed -n '2,11p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; exit 2 ;;
  esac
done

git rev-parse --is-inside-work-tree >/dev/null 2>&1 || {
  echo "error: not inside a git repository" >&2; exit 1; }

if [ -z "$REPO_URL" ]; then
  REPO_URL=$(git remote get-url origin 2>/dev/null | sed -E 's#^git@([^:]+):#https://\1/#; s#\.git$##' || true)
fi
if [ -z "$FROM" ]; then
  FROM=$(git describe --tags --abbrev=0 "$TO" 2>/dev/null || git rev-list --max-parents=0 "$TO" | tail -1)
fi
RANGE="$FROM..$TO"
[ "$FROM" = "$TO" ] && RANGE="$TO"
DATE=$(git log -1 --format=%cs "$TO" 2>/dev/null || date +%F)

# Collect "type|scope|subject|hash|breaking" lines, newest first.
collect() {
  git log --no-merges --reverse --format='%H%x1f%s%x1f%b%x1e' "$RANGE" | \
  while IFS= read -r -d $'\x1e' record; do
    record=$(printf '%s' "$record" | sed 's/^\n//')
    [ -n "$record" ] || continue
    hash=$(printf '%s' "$record" | cut -d $'\x1f' -f1)
    subject=$(printf '%s' "$record" | cut -d $'\x1f' -f2)
    body=$(printf '%s' "$record" | cut -d $'\x1f' -f3-)
    type="other"; scope=""; breaking=0; title="$subject"
    if printf '%s' "$subject" | grep -Eq '^[a-z]+(\([^)]+\))?!?: '; then
      type=$(printf '%s' "$subject" | sed -E 's/^([a-z]+).*/\1/')
      scope=$(printf '%s' "$subject" | sed -nE 's/^[a-z]+\(([^)]+)\).*/\1/p')
      title=$(printf '%s' "$subject" | sed -E 's/^[a-z]+(\([^)]+\))?!?: //')
      printf '%s' "$subject" | grep -Eq '^[a-z]+(\([^)]+\))?!:' && breaking=1
    fi
    printf '%s' "$body" | grep -q '^BREAKING CHANGE:' && breaking=1
    printf '%s|%s|%s|%s|%s\n' "$type" "$scope" "$title" "${hash:0:7}" "$breaking"
  done
}
ENTRIES=$(collect)

section() { # $1 heading, $2.. types (or "breaking")
  local heading="$1"; shift
  local lines=""
  while IFS='|' read -r type scope title hash breaking; do
    [ -n "$type" ] || continue
    local match=0 t
    for t in "$@"; do
      [ "$t" = "breaking" ] && [ "$breaking" = 1 ] && match=1
      [ "$t" = "$type" ] && [ "$breaking" = 0 ] && match=1
    done
    [ "$match" = 1 ] || continue
    local prefix=""; [ -n "$scope" ] && prefix="**$scope:** "
    local ref="$hash"
    [ -n "$REPO_URL" ] && ref="[$hash]($REPO_URL/commit/$hash)"
    lines+="- $prefix$title ($ref)"$'\n'
  done <<EOF
$ENTRIES
EOF
  [ -n "$lines" ] && printf '### %s\n\n%s\n' "$heading" "$lines"
}

render() {
  printf '## [%s] - %s\n\n' "$VERSION" "$DATE"
  if [ -z "$ENTRIES" ]; then
    printf '_No commits in range %s._\n' "$RANGE"; return
  fi
  section "Breaking Changes" breaking
  section "Added" feat
  section "Fixed" fix
  section "Changed" refactor perf style
  section "Documentation" docs
  section "Tests" test
  section "Build & CI" build ci chore
  # Anything not covered above (unknown or non-conventional subjects).
  local rest=""
  while IFS='|' read -r type scope title hash breaking; do
    case "$type" in feat|fix|refactor|perf|style|docs|test|build|ci|chore) continue;; esac
    [ "$breaking" = 1 ] && continue
    rest+="- $title ($hash)"$'\n'
  done <<EOF
$ENTRIES
EOF
  [ -n "$rest" ] && printf '### Other\n\n%s\n' "$rest"
}

if [ -n "$OUTPUT" ]; then render > "$OUTPUT"; echo "Wrote $OUTPUT" >&2; else render; fi
