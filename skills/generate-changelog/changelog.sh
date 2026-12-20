#!/usr/bin/env bash
# changelog.sh — Generate a structured CHANGELOG.md from git history.
# Usage: bash changelog.sh [--since <ref>] [--out CHANGELOG.md] [--repo <path>]
set -euo pipefail

OUT="CHANGELOG.md"
SINCE=""
REPO="."

while [ $# -gt 0 ]; do
  case "$1" in
    --since) SINCE="$2"; shift 2 ;;
    --out)   OUT="$2";   shift 2 ;;
    --repo)  REPO="$2";  shift 2 ;;
    -h|--help) echo "Usage: bash changelog.sh [--since <ref>] [--out FILE] [--repo DIR]"; exit 0 ;;
    *) echo "Unknown arg: $1" >&2; exit 1 ;;
  esac
done

cd "$REPO"
git rev-parse --git-dir >/dev/null 2>&1 || { echo "Not a git repo: $REPO" >&2; exit 1; }

# Determine range: since last tag, or since explicit ref, or last 100 commits
if [ -z "$SINCE" ]; then
  LAST_TAG="$(git describe --tags --abbrev=0 2>/dev/null || true)"
  if [ -n "$LAST_TAG" ]; then
    RANGE="${LAST_TAG}..HEAD"
    VERSION="$(git describe --tags --always)"
  else
    RANGE="HEAD"
    VERSION="$(git rev-parse --short HEAD)"
  fi
else
  RANGE="${SINCE}..HEAD"
  VERSION="$(git describe --tags --always 2>/dev/null || git rev-parse --short HEAD)"
fi

DATE="$(date -u +%Y-%m-%d)"
TMP="$(mktemp)"
{
  echo "# Changelog"
  echo
  echo "## [$VERSION] - $DATE"
  echo
} > "$TMP"

# Categorize by conventional-commit prefix; default -> Changed
declare -A BUCKETS=( [Added]="" [Fixed]="" [Changed]="" [Removed]="" )

while IFS=$'\t' read -r subject; do
  [ -z "$subject" ] && continue
  lower="$(printf '%s' "$subject" | tr '[:upper:]' '[:lower:]')"
  line="- $subject"
  case "$lower" in
    feat*|feature*|add*|new*)   BUCKETS[Added]+="$line"$'\n' ;;
    fix*|bug*|hotfix*|patch*)   BUCKETS[Fixed]+="$line"$'\n' ;;
    remove*|delete*|drop*|rm*)  BUCKETS[Removed]+="$line"$'\n' ;;
    *)                          BUCKETS[Changed]+="$line"$'\n' ;;
  esac
done < <(git log --no-merges --pretty=format:'%s' $RANGE)

for cat in Added Fixed Changed Removed; do
  if [ -n "${BUCKETS[$cat]}" ]; then
    {
      echo "### $cat"
      printf '%s' "${BUCKETS[$cat]}"
      echo
    } >> "$TMP"
  fi
done

mv "$TMP" "$OUT"
echo "Wrote $OUT ($VERSION, range: $RANGE)"
