#!/usr/bin/env bash
# changelog.sh — generate or update CHANGELOG.md from git history since the last tag.
#
# Usage:
#   bash changelog.sh [--repo DIR] [--since REF] [--version X.Y.Z]
#                     [--output FILE] [--date YYYY-MM-DD]
#
# - Collects non-merge commits since the last git tag (or --since REF;
#   all commits when the repo has no tags).
# - Auto-categorizes each commit into Added / Fixed / Changed / Removed
#   using Conventional Commits types plus keyword fallbacks.
# - Inserts a new Keep-a-Changelog section at the top of CHANGELOG.md
#   (creating the file with a standard header when missing) and prints
#   the generated section to stdout.
set -euo pipefail

REPO="."
SINCE=""
VERSION=""
OUTPUT=""
DATE="$(date +%F)"

usage() {
  cat <<'EOF'
Usage: bash changelog.sh [--repo DIR] [--since REF] [--version X.Y.Z]
                         [--output FILE] [--date YYYY-MM-DD]

Options:
  --repo DIR     Git repository to read (default: current directory)
  --since REF    Start ref/tag/commit (default: last git tag)
  --version V    Version heading for the new section (default: Unreleased)
  --output FILE  Changelog file (default: CHANGELOG.md in the repo)
  --date DATE    Release date, YYYY-MM-DD (default: today)
  -h, --help     Show this help
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --repo)    REPO="$2"; shift 2 ;;
    --since)   SINCE="$2"; shift 2 ;;
    --version) VERSION="$2"; shift 2 ;;
    --output)  OUTPUT="$2"; shift 2 ;;
    --date)    DATE="$2"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "error: unknown option: $1" >&2; usage >&2; exit 2 ;;
  esac
done

cd "$REPO"
if ! git rev-parse --git-dir >/dev/null 2>&1; then
  echo "error: not a git repository: $REPO" >&2
  exit 1
fi
OUTPUT="${OUTPUT:-CHANGELOG.md}"

# --- Determine the commit range -------------------------------------------
if [[ -n "$SINCE" ]]; then
  RANGE="$SINCE..HEAD"
  RANGE_LABEL="$SINCE"
else
  LAST_TAG="$(git describe --tags --abbrev=0 2>/dev/null || true)"
  if [[ -n "$LAST_TAG" ]]; then
    RANGE="$LAST_TAG..HEAD"
    RANGE_LABEL="$LAST_TAG"
  else
    RANGE="HEAD"
    RANGE_LABEL="(no tags — full history)"
  fi
fi

# --- Collect commits --------------------------------------------------------
# Hashes of commits whose body declares a breaking change.
BREAKING_HASHES="$(git log "$RANGE" --no-merges --grep='BREAKING CHANGE' --pretty=format:'%H' 2>/dev/null || true)"

TMPDIR_WORK="$(mktemp -d)"
trap 'rm -rf "$TMPDIR_WORK"' EXIT
for cat in Added Fixed Changed Removed; do : > "$TMPDIR_WORK/$cat.txt"; done

COUNT=0
while IFS="$(printf '\037')" read -r HASH SHORT SUBJECT; do
  [[ -z "${HASH:-}" ]] && continue
  # Skip release/version-bump noise.
  case "$SUBJECT" in
    "chore(release)"*|"chore: release"*|"Release v"*|"release v"*) continue ;;
  esac
  COUNT=$((COUNT + 1))

  LOWER="$(printf '%s' "$SUBJECT" | tr '[:upper:]' '[:lower:]')"
  TYPE=""
  SCOPE=""
  CC_RE='^([a-z]+)(\(([^)]*)\))?!?:[[:space:]]'
  if [[ "$LOWER" =~ $CC_RE ]]; then
    TYPE="${BASH_REMATCH[1]}"
    SCOPE="${BASH_REMATCH[3]:-}"
  fi

  CATEGORY="Changed"
  REMOVE_RE='(^|[^a-z])(remove|removes|removed|delete|deletes|drop|drops)[[:space:]]'
  FIX_RE='^(fix|fixes|fixed)[[:space:]]'
  ADD_RE='^(add|adds|added)[[:space:]]'
  case "$TYPE" in
    feat) CATEGORY="Added" ;;
    fix|bugfix|hotfix) CATEGORY="Fixed" ;;
    remove|removed|delete) CATEGORY="Removed" ;;
    *)
      if   [[ "$LOWER" =~ $REMOVE_RE ]]; then CATEGORY="Removed"
      elif [[ "$LOWER" =~ $FIX_RE ]]; then CATEGORY="Fixed"
      elif [[ "$LOWER" =~ $ADD_RE ]]; then CATEGORY="Added"
      fi
      ;;
  esac

  # Clean the subject: strip the conventional-commit prefix, capitalize.
  CLEAN="$(printf '%s' "$SUBJECT" | sed -E 's/^[A-Za-z]+(\([^)]*\))?!?:[[:space:]]*//')"
  CLEAN="$(printf '%s' "$CLEAN" | awk '{ print toupper(substr($0,1,1)) substr($0,2) }')"
  [[ -n "$SCOPE" ]] && CLEAN="$CLEAN ($SCOPE)"

  # Breaking-change marker: "!" in the prefix or BREAKING CHANGE in the body.
  BANG_RE='^[A-Za-z]+(\([^)]*\))?!:'
  if [[ "$SUBJECT" =~ $BANG_RE ]] || printf '%s\n' "$BREAKING_HASHES" | grep -qx "$HASH"; then
    CLEAN="$CLEAN ⚠️ BREAKING"
  fi

  printf -- '- %s (%s)\n' "$CLEAN" "$SHORT" >> "$TMPDIR_WORK/$CATEGORY.txt"
done < <(git log "$RANGE" --no-merges --reverse --pretty=format:'%H%x1f%h%x1f%s%x1e' | tr '\036' '\n' | sed '/^$/d')

if [[ "$COUNT" -eq 0 ]]; then
  echo "No commits since $RANGE_LABEL — $OUTPUT unchanged."
  exit 0
fi

# Guard against generating the same release section twice.
if [[ -n "$VERSION" && -f "$OUTPUT" ]] && grep -qF "## [$VERSION]" "$OUTPUT"; then
  echo "Section [$VERSION] already exists in $OUTPUT — nothing to do."
  exit 0
fi

# --- Build the new section --------------------------------------------------
SECTION="$TMPDIR_WORK/section.md"
{
  if [[ -n "$VERSION" ]]; then
    printf '## [%s] - %s\n' "$VERSION" "$DATE"
  else
    printf '## [Unreleased]\n'
  fi
  for cat in Added Changed Fixed Removed; do
    if [[ -s "$TMPDIR_WORK/$cat.txt" ]]; then
      printf '\n### %s\n\n' "$cat"
      cat "$TMPDIR_WORK/$cat.txt"
    fi
  done
} > "$SECTION"

# --- Insert into the changelog file ----------------------------------------
if [[ -f "$OUTPUT" ]]; then
  MERGED="$TMPDIR_WORK/merged.md"
  FIRST_H2="$(grep -n '^## ' "$OUTPUT" | head -n 1 | cut -d: -f1 || true)"
  if [[ -n "$FIRST_H2" ]]; then
    head -n $((FIRST_H2 - 1)) "$OUTPUT" > "$MERGED"
    printf '\n' >> "$MERGED"
    cat "$SECTION" >> "$MERGED"
    tail -n +"$FIRST_H2" "$OUTPUT" >> "$MERGED"
  else
    cat "$OUTPUT" > "$MERGED"
    printf '\n' >> "$MERGED"
    cat "$SECTION" >> "$MERGED"
  fi
  mv "$MERGED" "$OUTPUT"
else
  {
    printf '# Changelog\n\n'
    printf 'All notable changes to this project will be documented in this file.\n\n'
    printf 'The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),\n'
    printf 'and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).\n\n'
    cat "$SECTION"
  } > "$OUTPUT"
fi

echo "Wrote $COUNT commit(s) since $RANGE_LABEL to $OUTPUT:"
echo
cat "$SECTION"
