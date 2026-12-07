#!/usr/bin/env bash
#
# changelog.sh — generate a structured CHANGELOG.md from git history.
#
# Collects non-merge commits since the last git tag (or full history when
# there is no tag), auto-categorizes them into Added / Fixed / Changed /
# Removed (Keep a Changelog format), and inserts the new section at the top
# of an existing CHANGELOG.md — or creates the file with a standard header.
#
# Conventional Commits (feat:, fix:, refactor:, perf:, remove: …, with optional
# scope and ! breaking marker) are mapped precisely; anything else falls back
# to keyword matching on the subject line. "BREAKING CHANGE:" in the commit
# body also flags the entry. Re-running the same release is a no-op.
#
# Usage:
#   bash changelog.sh [options]
#
# Options:
#   --since <ref>     commits since <ref>        (default: last tag, or all)
#   --version <ver>   version label for section  (default: Unreleased, or 0.1.0)
#   --output <file>   target file                (default: CHANGELOG.md)
#   --dry-run         print the section to stdout instead of writing
#   --force           rewrite an existing section for the same version
#   -h, --help        show this help
#
# Exit codes: 0 ok (including no-op) · 1 not a repo / no commits · 2 bad usage
#
# Requires: bash 3.2+, git. No other dependencies.

set -eu

VERSION_LABEL=""
SINCE_REF=""
OUT_FILE="CHANGELOG.md"
DRY_RUN=0
FORCE=0

die() { printf 'changelog: %s\n' "$1" >&2; exit "${2:-1}"; }

usage() {
  cat <<'HELP'
changelog.sh — structured CHANGELOG.md from git history

  bash changelog.sh [--since REF] [--version VER] [--output FILE]
                    [--dry-run] [--force]

  --since <ref>     commits since <ref>       (default: last tag, or all)
  --version <ver>   version label for section (default: Unreleased, or 0.1.0)
  --output <file>   target file               (default: CHANGELOG.md)
  --dry-run         print the section to stdout instead of writing
  --force           rewrite an existing section for the same version
  -h, --help        show this help
HELP
}

while [ $# -gt 0 ]; do
  case "$1" in
    --since)   [ $# -ge 2 ] || die "--since needs a ref" 2; SINCE_REF="$2"; shift 2 ;;
    --version) [ $# -ge 2 ] || die "--version needs a value" 2; VERSION_LABEL="$2"; shift 2 ;;
    --output)  [ $# -ge 2 ] || die "--output needs a file" 2; OUT_FILE="$2"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    --force)   FORCE=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *)         die "unknown option: $1 (see --help)" 2 ;;
  esac
done

git rev-parse --git-dir >/dev/null 2>&1 || die "not a git repository"
git rev-parse HEAD >/dev/null 2>&1 || die "repository has no commits yet"

# ---------------------------------------------------------------- range ---
LAST_TAG="$(git describe --tags --abbrev=0 2>/dev/null || true)"
if [ -n "$SINCE_REF" ]; then
  RANGE="$SINCE_REF..HEAD"
  RANGE_DESC="since $SINCE_REF"
elif [ -n "$LAST_TAG" ]; then
  RANGE="$LAST_TAG..HEAD"
  RANGE_DESC="since tag $LAST_TAG"
else
  RANGE="HEAD"
  RANGE_DESC="full history (no tags found)"
fi

if [ -z "$VERSION_LABEL" ]; then
  if [ -n "$LAST_TAG" ]; then
    VERSION_LABEL="Unreleased"
  else
    VERSION_LABEL="0.1.0"
  fi
fi
RELEASE_DATE="$(date +%Y-%m-%d)"

# ------------------------------------------------------- collect commits ---
# One record per commit: "<subject>\x1f<body>\x1e"
raw_commits="$(git log $RANGE --no-merges --pretty=format:'%s%x1f%b%x1e' 2>/dev/null || true)"

added=""
fixed=""
changed=""
removed=""
count=0
skipped=0

while IFS= read -r -d $'\x1e' record; do
  # git log inserts a newline between records — strip it from each subject
  record="${record#$'\n'}"
  [ -n "$record" ] || continue
  case "$record" in
    *$'\x1f'*)
      subject="${record%%$'\x1f'*}"
      body="${record#*$'\x1f'}"
      ;;
    *)
      subject="$record"
      body=""
      ;;
  esac
  # strip CRs that Windows-authored commits may carry
  subject="$(printf '%s' "$subject" | tr -d '\r')"
  body="$(printf '%s' "$body" | tr -d '\r')"
  [ -n "$subject" ] || { skipped=$((skipped + 1)); continue; }

  # --- conventional commit? type(scope)[!]: desc
  ctype=""
  desc="$subject"
  breaking=0
  if printf '%s' "$subject" | grep -qE '^[a-zA-Z]+(\([^)]*\))?!?:'; then
    prefix="${subject%%:*}"
    ctype="$(printf '%s' "$prefix" | sed -E 's/^([a-zA-Z]+).*/\1/' | tr 'A-Z' 'a-z')"
    desc="$(printf '%s' "$subject" | sed -E 's/^[a-zA-Z]+(\([^)]*\))?!?:[[:space:]]*//')"
    case "$prefix" in
      *'!'*) breaking=1 ;;
    esac
  fi
  if [ "$breaking" -eq 0 ] && printf '%s' "$body" | grep -q '^BREAKING CHANGE:'; then
    breaking=1
  fi
  [ -n "$desc" ] || desc="$subject"

  # --- map to a Keep a Changelog section
  section=""
  case "$ctype" in
    feat)                                  section="added" ;;
    fix)                                   section="fixed" ;;
    remove|del)                            section="removed" ;;
    refactor|perf|style|build|ci|test|docs|chore|revert)
                                           section="changed" ;;
  esac

  # --- keyword fallback for non-conventional commits
  if [ -z "$section" ]; then
    low="$(printf '%s' "$desc" | tr 'A-Z' 'a-z')"
    if printf '%s' "$low" | grep -qE '^(add|create|introduce|new|support)([ :,-]|$)'; then
      section="added"
    elif printf '%s' "$low" | grep -qE '^(fix|fixes|fixed|resolve|resolves|close|closes|patch|correct|repair)([ :,-]|$)'; then
      section="fixed"
    elif printf '%s' "$low" | grep -qE '^(remove|removes|delete|deletes|drop|drops|retire|retires)([ :,-]|$)'; then
      section="removed"
    else
      section="changed"
    fi
  fi

  entry="- $desc"
  [ "$breaking" -eq 1 ] && entry="- ⚠️ BREAKING: $desc"

  count=$((count + 1))
  case "$section" in
    added)   added="${added}${entry}"$'\n' ;;
    fixed)   fixed="${fixed}${entry}"$'\n' ;;
    removed) removed="${removed}${entry}"$'\n' ;;
    *)       changed="${changed}${entry}"$'\n' ;;
  esac
done <<EOF
$raw_commits
EOF

if [ "$count" -eq 0 ]; then
  printf 'changelog: no new commits %s — nothing to add\n' "$RANGE_DESC" >&2
  exit 0
fi

# ------------------------------------------------------- build the entry ---
entry="## [${VERSION_LABEL}] - ${RELEASE_DATE}"$'\n'
append_section() {
  [ -n "$2" ] || return 0
  local content
  content="$(printf '%s' "$2")"   # strip trailing newlines to avoid doubles
  entry="${entry}"$'\n'"### $1"$'\n\n'"${content}"$'\n'
}
append_section "Added"   "$added"
append_section "Fixed"   "$fixed"
append_section "Changed" "$changed"
append_section "Removed" "$removed"

printf 'changelog: %d commits %s → added=%d fixed=%d changed=%d removed=%d skipped=%d\n' \
  "$count" "$RANGE_DESC" \
  "$(printf '%s' "$added"   | grep -c '^- ' || true)" \
  "$(printf '%s' "$fixed"   | grep -c '^- ' || true)" \
  "$(printf '%s' "$changed" | grep -c '^- ' || true)" \
  "$(printf '%s' "$removed" | grep -c '^- ' || true)" \
  "$skipped" >&2

if [ "$DRY_RUN" -eq 1 ]; then
  printf '%s' "$entry"
  exit 0
fi

# ----------------------------------------------------------- write file ---
HEADER='# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).'

if [ ! -f "$OUT_FILE" ]; then
  printf '%s\n\n%s' "$HEADER" "$entry" > "$OUT_FILE"
  printf 'changelog: created %s\n' "$OUT_FILE" >&2
  exit 0
fi

# idempotency: same version section already present?
if grep -qF "## [${VERSION_LABEL}]" "$OUT_FILE" && [ "$FORCE" -eq 0 ]; then
  printf 'changelog: section [%s] already present in %s — no-op (use --force to rewrite)\n' \
    "$VERSION_LABEL" "$OUT_FILE" >&2
  exit 0
fi

tmp="$(mktemp "${TMPDIR:-/tmp}/changelog.XXXXXX")"
first_version_line="$(grep -n '^## \[' "$OUT_FILE" | head -1 | cut -d: -f1 || true)"

if [ -n "$first_version_line" ]; then
  # insert the new section above the oldest existing one, keep preamble.
  # (BSD awk rejects newlines inside -v values, so pass via a file.)
  ins_file="$(mktemp "${TMPDIR:-/tmp}/changelog-ins.XXXXXX")"
  printf '%s' "$entry" > "$ins_file"
  awk -v at="$first_version_line" -v insf="$ins_file" '
    FNR == at { while ((getline line < insf) > 0) print line; close(insf); print "" }
    { print }
  ' "$OUT_FILE" > "$tmp"
  rm -f "$ins_file"
else
  # no version sections yet — append after the preamble
  printf '%s\n\n%s' "$(cat "$OUT_FILE")" "$entry" > "$tmp"
fi

mv "$tmp" "$OUT_FILE"
printf 'changelog: updated %s (section [%s] inserted)\n' "$OUT_FILE" "$VERSION_LABEL" >&2