#!/usr/bin/env bash
#
# changelog.sh — Generate a structured CHANGELOG.md from git history.
#
# Reads commits since the latest git tag (or --from <tag>), classifies
# Conventional Commits into Added / Fixed / Changed / Removed, and writes
# a Keep-a-Changelog-style section to CHANGELOG.md (or --output <file>).
#
# Usage:
#   bash changelog.sh [--from <tag>] [--version <ver>] [--output <file>] [--help]
#
# No dependencies beyond bash + git. Works on bash 3.2+ (macOS, Linux, Git Bash).

set -u

PROG="$(basename "$0")"
VERSION=""
FROM_TAG=""
OUTPUT="CHANGELOG.md"

usage() {
  cat <<USAGE
Usage: $PROG [--from <tag>] [--version <ver>] [--output <file>] [--help]

Options:
  --from <tag>     Start from this git tag (default: latest tag)
  --version <ver>  Version header for the new section (default: Unreleased)
  --output <file>  Output file (default: CHANGELOG.md)
  --help           Show this help and exit
USAGE
  exit 0
}

err() { echo "$PROG: $*" >&2; }

while [ $# -gt 0 ]; do
  case "$1" in
    --from) FROM_TAG="$2"; shift 2 ;;
    --from=*) FROM_TAG="${1#--from=}"; shift ;;
    --version) VERSION="$2"; shift 2 ;;
    --version=*) VERSION="${1#--version=}"; shift ;;
    --output) OUTPUT="$2"; shift 2 ;;
    --output=*) OUTPUT="${1#--output=}"; shift ;;
    --help|-h) usage ;;
    *) err "unknown option: $1"; usage >&2; exit 2 ;;
  esac
done

if ! git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  err "not inside a git repository"; exit 1
fi

# Resolve the base tag: latest tag when --from is not given.
if [ -z "$FROM_TAG" ]; then
  FROM_TAG="$(git describe --tags --abbrev=0 2>/dev/null)" || true
fi

# Collect commits (oldest first): "hash<0x1f>subject"
if [ -n "$FROM_TAG" ]; then
  if ! git rev-parse --verify --quiet "$FROM_TAG" >/dev/null 2>&1; then
    err "tag '$FROM_TAG' not found"; exit 1
  fi
  COMMITS="$(git log --reverse --format="%h%x1f%s" "${FROM_TAG}..HEAD")"
else
  COMMITS="$(git log --reverse --format="%h%x1f%s" HEAD)"
fi

# Category buckets
sec_added=""
sec_fixed=""
sec_changed=""
sec_removed=""

# Classify one commit line: "hash<0x1f>subject"
# Glob matching (no regex capture groups) keeps this compatible with bash 3.2.
classify() {
  local line="$1"
  local hash="${line%%$'\x1f'*}"
  local subject="${line#*$'\x1f'}"
  local type="other" scope="" desc=""

  if [[ "$subject" == feat:* || "$subject" == "feat("* || "$subject" == feat!* ]]; then
    type="feat"
  elif [[ "$subject" == fix:* || "$subject" == "fix("* || "$subject" == fix!* ]]; then
    type="fix"
  elif [[ "$subject" == remove:* || "$subject" == "remove("* || "$subject" == remove!* || \
          "$subject" == revert:* || "$subject" == "revert("* || "$subject" == revert!* ]]; then
    type="remove"
  else
    type="other"
  fi

  # Description: text after the first colon, with one leading space trimmed.
  desc="${subject#*:}"
  desc="${desc# }"

  # Scope: feat(api): -> api
  if [[ "$subject" == *\(*\)* ]]; then
    scope="${subject#*\(}"
    scope="${scope%%\)*}"
  fi

  # Breaking change: feat!: or feat(api)!:
  if [[ "$subject" == *!:* ]]; then
    desc="${desc} **BREAKING**"
  fi

  local prefix=""
  [ -n "$scope" ] && prefix="${scope}: "

  case "$type" in
    feat)  sec_added+="- ${prefix}${desc} (\`${hash}\`)"$'\n' ;;
    fix)   sec_fixed+="- ${prefix}${desc} (\`${hash}\`)"$'\n' ;;
    remove|revert) sec_removed+="- ${prefix}${desc} (\`${hash}\`)"$'\n' ;;
    *)     sec_changed+="- ${prefix}${desc} (\`${hash}\`)"$'\n' ;;
  esac
}

if [ -n "$COMMITS" ]; then
  while IFS= read -r line; do
    [ -n "$line" ] && classify "$line"
  done <<< "$COMMITS"
fi

TODAY="$(date +%Y-%m-%d)"
HEADER_VER="${VERSION:-Unreleased}"

new_section="## [${HEADER_VER}] - ${TODAY}"
if [ -n "$sec_added" ]; then
  new_section+=$'\n\n### Added'$'\n'"$sec_added"
fi
if [ -n "$sec_fixed" ]; then
  new_section+=$'\n\n### Fixed'$'\n'"$sec_fixed"
fi
if [ -n "$sec_changed" ]; then
  new_section+=$'\n\n### Changed'$'\n'"$sec_changed"
fi
if [ -n "$sec_removed" ]; then
  new_section+=$'\n\n### Removed'$'\n'"$sec_removed"
fi
if [ -z "$sec_added$sec_fixed$sec_changed$sec_removed" ]; then
  new_section+=$'\n\n*No commits since '"${FROM_TAG:-the beginning}"'.*'
fi

# Write (or merge into) the output file, preserving older release sections.
if [ -f "$OUTPUT" ]; then
  preamble="$(awk '/^## \[/{exit} {print}' "$OUTPUT")"
  old_tail="$(awk '/^## \[/{f=1} f{print}' "$OUTPUT")"
  {
    if [ -n "$preamble" ]; then
      printf '%s\n' "$preamble"
    fi
    printf '%s\n' "$new_section"
    if [ -n "$old_tail" ]; then
      printf '\n%s' "$old_tail"
    fi
  } > "${OUTPUT}.tmp"
else
  {
    printf '# Changelog\n\nAll notable changes to this project will be documented in this file.\n\nThe format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),\nand this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).\n\n'
    printf '%s\n' "$new_section"
  } > "${OUTPUT}.tmp"
fi
mv "${OUTPUT}.tmp" "$OUTPUT"
echo "CHANGELOG written to $OUTPUT"
