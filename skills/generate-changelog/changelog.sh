#!/usr/bin/env bash
#
# changelog.sh - generate a structured CHANGELOG.md from git history.
#
# Categories follow "Conventional Commits" (feat/fix/remove/... with optional
# scope and "!" for breaking changes) with a keyword fallback for plain
# commit messages. Output format is inspired by "Keep a Changelog".
#
# Usage:
#   bash changelog.sh [options]
#
# Options:
#   --from <ref>        Starting ref (exclusive). Default: most recent tag
#                       reachable from HEAD. If the repo has no tags, the
#                       whole history is used.
#   --to <ref>          Ending ref. Default: HEAD.
#   --version <name>    Version label for the section header.
#                       Default: "Unreleased".
#   -o, --output <file> Output file. Default: ./CHANGELOG.md
#   --stdout            Print to stdout instead of writing a file.
#   --include-merges    Include merge commits (under "Changed").
#   --include-chore     Include chore/ci/build/test/style commits (under "Other").
#   -h, --help          Show help.
#
set -euo pipefail

VERSION="Unreleased"
FROM_REF=""
TO_REF="HEAD"
OUT_FILE="CHANGELOG.md"
STDOUT_ONLY=0
INCLUDE_MERGES=0
INCLUDE_CHORE=0
MERGES_FLAG=""

usage() {
  sed -n '3,25p' "$0" | sed 's/^# \{0,1\}//'
}

while [ $# -gt 0 ]; do
  case "$1" in
    --from)          FROM_REF="${2:?--from needs a value}"; shift 2 ;;
    --to)            TO_REF="${2:?--to needs a value}"; shift 2 ;;
    --version)       VERSION="${2:?--version needs a value}"; shift 2 ;;
    -o|--output)     OUT_FILE="${2:?--output needs a value}"; shift 2 ;;
    --stdout)        STDOUT_ONLY=1; shift ;;
    --include-merges) INCLUDE_MERGES=1; MERGES_FLAG="--merges"; shift ;;
    --include-chore) INCLUDE_CHORE=1; shift ;;
    -h|--help)       usage; exit 0 ;;
    *) echo "changelog.sh: unknown option '$1' (try --help)" >&2; exit 1 ;;
  esac
done

die() { echo "changelog.sh: $*" >&2; exit 1; }

git rev-parse --git-dir >/dev/null 2>&1 || die "not inside a git repository"
REPO_ROOT="$(git rev-parse --show-toplevel)"
cd "$REPO_ROOT"

# Resolve the base ref: explicit --from, otherwise the most recent tag.
if [ -z "$FROM_REF" ]; then
  FROM_REF="$(git describe --tags --abbrev=0 2>/dev/null || true)"
  if [ -z "$FROM_REF" ]; then
    echo "changelog.sh: warning: no git tags found - using the full history" >&2
  fi
fi

if [ -n "$FROM_REF" ]; then
  git rev-parse --verify --quiet "${FROM_REF}^{commit}" >/dev/null \
    || die "ref '${FROM_REF}' not found"
  RANGE="${FROM_REF}..${TO_REF}"
  echo "changelog.sh: commits in ${RANGE}" >&2
else
  RANGE="${TO_REF}"
fi

git rev-parse --verify --quiet "${TO_REF}^{commit}" >/dev/null || die "ref '${TO_REF}' not found"

# Collect commits (default: merge commits excluded).
LOG_ARGS=(log --no-merges --reverse "$RANGE"
             --pretty=tformat:"%h%x1f%s%x1f%b%x1e")
[ -n "$MERGES_FLAG" ] && LOG_ARGS=(log --reverse "$RANGE"
             --pretty=tformat:"%h%x1f%s%x1f%b%x1e")

RAW="$(git "${LOG_ARGS[@]}")"
[ -n "$RAW" ] || { echo "changelog.sh: no commits in range - nothing to do" >&2; exit 0; }

added=(); fixed=(); changed=(); removed=(); other=(); breaking=()

lower() { printf '%s' "$1" | tr '[:upper:]' '[:lower:]'; }

while IFS= read -r -d $'\x1e' record; do
  NL=$'\n'
  record="${record#"$NL"}"
  [ -n "$record" ] || continue
  hash="${record%%$'\x1f'*}"
  rest="${record#*$'\x1f'}"
  subject="${rest%%$'\x1f'*}"
  if [[ "$rest" == *$'\x1f'* ]]; then body="${rest#*$'\x1f'}"; else body=""; fi

  category=""
  scope=""
  desc="$subject"
  is_breaking=0

  if [[ "$subject" =~ ^([a-zA-Z]+)(\(([^\)]*)\))?(!)?:[[:space:]]*(.+)$ ]]; then
    ctype="$(lower "${BASH_REMATCH[1]}")"
    scope="${BASH_REMATCH[3]}"
    desc="${BASH_REMATCH[5]}"
    [ -n "${BASH_REMATCH[4]}" ] && is_breaking=1
    case "$ctype" in
      feat|add|feature|features)                 category="Added" ;;
      fix|fixes|bugfix)                          category="Fixed" ;;
      remove|removes|delete|deletes)             category="Removed" ;;
      chore|ci|build|test|tests|style)           category="Other" ;;
      perf|refactor|revert|revert*|docs|doc)     category="Changed" ;;
      *)                                         category="Changed" ;;
    esac
  else
    # Plain (non-conventional) commit: keyword fallback on the first word.
    word="$(lower "${subject%% *}" | tr -cd 'a-z')"
    scope=""
    case "$word" in
      add|adds|adding|feature|new)      category="Added" ;;
      fix|fixes|fixed|patch|hotfix)     category="Fixed" ;;
      remove|removes|removing|delete|drop|drop) category="Removed" ;;
      *)                                category="Changed" ;;
    esac
  fi

  if printf '%s' "$body" | grep -qiE 'BREAKING[ -]CHANGE'; then
    is_breaking=1
  fi

  # Render the entry: - **scope:** desc ([hash])
  entry="- "
  [ -n "$scope" ] && entry+="**${scope}:** "
  entry+="${desc} (\`${hash}\`)"

  case "$category" in
    Added)   added+=("$entry") ;;
    Fixed)   fixed+=("$entry") ;;
    Removed) removed+=("$entry") ;;
    Changed) changed+=("$entry") ;;
    Other)   [ "$INCLUDE_CHORE" -eq 1 ] && other+=("$entry") ;;
  esac

  if [ "$is_breaking" -eq 1 ]; then
    bentry="- "
    [ -n "$scope" ] && bentry+="**${scope}:** "
    bentry+="${desc} (\`${hash}\`)"
    breaking+=("$bentry")
  fi
done < <(printf '%s' "$RAW")

total=$(( ${#added[@]} + ${#fixed[@]} + ${#changed[@]} + ${#removed[@]} + ${#other[@]} ))
[ "$total" -gt 0 ] || { echo "changelog.sh: no commits in range - nothing to do" >&2; exit 0; }

TODAY="$(date +%Y-%m-%d)"
header="# Changelog

## ${VERSION} - ${TODAY}"

out="$header"

if [ "${#breaking[@]}" -gt 0 ]; then
  out+="

### Breaking changes

$(printf '%s\n' "${breaking[@]}")"
fi

append_section() {
  local title="$1"; shift
  local items=("$@")
  [ "${#items[@]}" -gt 0 ] || return 0
  out+="

### ${title}

$(printf '%s\n' "${items[@]}")"
}

append_section "Added"   ${added[@]+"${added[@]}"}
append_section "Fixed"   ${fixed[@]+"${fixed[@]}"}
append_section "Changed" ${changed[@]+"${changed[@]}"}
append_section "Removed" ${removed[@]+"${removed[@]}"}
append_section "Other"   ${other[@]+"${other[@]}"}

if [ "$STDOUT_ONLY" -eq 1 ]; then
  printf '%s\n' "$out"
else
  printf '%s\n' "$out" > "$OUT_FILE"
  echo "changelog.sh: wrote ${OUT_FILE} (${total} commits, ${#breaking[@]} breaking)" >&2
fi