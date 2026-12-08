#!/usr/bin/env bash
# changelog.sh — generate a structured CHANGELOG.md from git history.
#
# Fetches commits since the last git tag (or from the beginning if there are no
# tags), categorizes them into Added / Fixed / Changed / Removed, and writes a
# Keep-a-Changelog-style entry to CHANGELOG.md.
#
# Usage:
#   bash changelog.sh
#   bash changelog.sh --from v1.2.0
#   bash changelog.sh --version 1.3.0 --output docs/CHANGELOG.md
set -euo pipefail

usage() {
  cat <<'EOF'
Usage: bash changelog.sh [options]

  --from <tag>      Commit range starts after <tag> (default: last tag)
  --output <file>   Output file (default: CHANGELOG.md)
  --version <label> Section heading (default: Unreleased)
  -h, --help        Show this help

Commit subjects are categorized by Conventional Commits prefix:
  feat/add/new        -> Added
  fix/bugfix/hotfix   -> Fixed
  remove/delete/drop  -> Removed
  everything else     -> Changed
EOF
}

FROM=""
OUTPUT="CHANGELOG.md"
VERSION=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --from)    FROM="${2:?--from requires a value}"; shift 2 ;;
    --output)  OUTPUT="${2:?--output requires a value}"; shift 2 ;;
    --version) VERSION="${2:?--version requires a value}"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage; exit 1 ;;
  esac
done

repo_root="$(git rev-parse --show-toplevel 2>/dev/null || true)"
if [[ -z "$repo_root" ]]; then
  echo "changelog.sh: not inside a git repository" >&2
  exit 1
fi
cd "$repo_root"

if [[ -z "$FROM" ]]; then
  FROM="$(git describe --tags --abbrev=0 2>/dev/null || true)"
fi

if [[ -n "$FROM" ]]; then
  RANGE="${FROM}..HEAD"
else
  RANGE="HEAD"
fi

today="$(date -u +%Y-%m-%d)"
heading="${VERSION:-Unreleased}"

added=()
fixed=()
changed=()
removed=()

while IFS= read -r subject; do
  [[ -z "$subject" ]] && continue

  breaking=0
  if [[ "$subject" =~ ^([A-Za-z]+)(\([^\)]*\))?\!:[[:space:]]*(.+)$ ]]; then
    type="${BASH_REMATCH[1]}"; scope="${BASH_REMATCH[2]}"; msg="${BASH_REMATCH[3]}"; breaking=1
  elif [[ "$subject" =~ ^([A-Za-z]+)(\([^\)]*\))?:[[:space:]]*(.+)$ ]]; then
    type="${BASH_REMATCH[1]}"; scope="${BASH_REMATCH[2]}"; msg="${BASH_REMATCH[3]}"
  else
    type=""; scope=""; msg="$subject"
  fi
  type="$(printf '%s' "$type" | tr '[:upper:]' '[:lower:]')"
  scope="${scope#(}"; scope="${scope%)}"

  line="- "
  [[ "$breaking" -eq 1 ]] && line+="**BREAKING** "
  [[ -n "$scope" ]] && line+="${scope}: "
  line+="$msg"

  case "$type" in
    feat|feature|add|new)                  added+=("$line") ;;
    fix|bugfix|hotfix|bug)                 fixed+=("$line") ;;
    remove|removed|delete|drop|deprecate|deprecated) removed+=("$line") ;;
    *)                                     changed+=("$line") ;;
  esac
done < <(git log "$RANGE" --no-merges --pretty=format:%s 2>/dev/null)

emit_category() {
  local title="$1"; shift
  if (( $# > 0 )); then
    printf '\n### %s\n' "$title"
    local item
    for item in "$@"; do
      printf '%s\n' "$item"
    done
  fi
}

section="$(mktemp)"
{
  printf '## [%s] - %s\n' "$heading" "$today"
  emit_category "Added"   ${added[@]+"${added[@]}"}
  emit_category "Fixed"   ${fixed[@]+"${fixed[@]}"}
  emit_category "Changed" ${changed[@]+"${changed[@]}"}
  emit_category "Removed" ${removed[@]+"${removed[@]}"}
} > "$section"

if [[ -f "$OUTPUT" ]]; then
  tmp_out="$(mktemp)"
  first_line="$(head -n 1 "$OUTPUT")"
  if [[ "$first_line" == "# Changelog" ]]; then
    { printf '# Changelog\n\n'; cat "$section"; printf '\n'; tail -n +2 "$OUTPUT"; } > "$tmp_out"
  else
    { cat "$section"; printf '\n'; cat "$OUTPUT"; } > "$tmp_out"
  fi
  mv "$tmp_out" "$OUTPUT"
else
  { printf '# Changelog\n\n'; cat "$section"; printf '\n'; } > "$OUTPUT"
fi

rm -f "$section"

count=$(( ${#added[@]} + ${#fixed[@]} + ${#changed[@]} + ${#removed[@]} ))
echo "Wrote ${OUTPUT}: ${count} commit(s) since ${FROM:-the first commit}." >&2
