#!/usr/bin/env bash
# changelog.sh — build a structured CHANGELOG section from git history.
#
#   ./changelog.sh                 # commits since the last tag, printed to stdout
#   ./changelog.sh --write         # prepend the section to CHANGELOG.md
#   ./changelog.sh --since v1.2.0  # explicit base
#   ./changelog.sh --version 1.3.0 # heading version (default: "Unreleased")
#
# Categorisation is by conventional-commit prefix, with a keyword fallback for
# repos that never adopted the convention:
#
#   feat / add / new        -> Added
#   fix / hotfix / bug      -> Fixed
#   refactor / perf / docs
#   / style / chore / ci    -> Changed
#   remove / drop / delete  -> Removed
#
# Breaking changes (a "!" after the type, or BREAKING CHANGE in the body) are
# pulled out of their category into their own section, because that is the one
# thing a changelog reader must not miss.
set -euo pipefail

BASE=""
VERSION="Unreleased"
WRITE=0
DATE="$(date +%Y-%m-%d)"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --since) BASE="$2"; shift 2 ;;
    --version) VERSION="$2"; shift 2 ;;
    --write) WRITE=1; shift ;;
    -h|--help)
      sed -n '2,22p' "$0"; exit 0 ;;
    *) echo "unknown flag: $1" >&2; exit 2 ;;
  esac
done

if [[ -z "$BASE" ]]; then
  BASE="$(git describe --tags --abbrev=0 2>/dev/null || true)"
fi

if [[ -n "$BASE" ]]; then
  RANGE="${BASE}..HEAD"
else
  RANGE="HEAD"
fi

# One record per commit: short hash, subject, body (flattened).
mapfile -t RECORDS < <(
  git log "$RANGE" --no-merges --pretty=format:'%h%x1f%s%x1f%b%x1e' 2>/dev/null | tr -d '\r'
)

added=(); fixed=(); changed=(); removed=(); breaking=()

lower() { printf '%s' "$1" | tr '[:upper:]' '[:lower:]'; }

for rec in "${RECORDS[@]}"; do
  [[ -z "$rec" ]] && continue
  IFS=$'\x1f' read -r hash subject body <<< "$rec"
  subj_l="$(lower "$subject")"
  body_l="$(lower "$body")"
  entry="- ${subject} (\`${hash}\`)"

  is_breaking=0
  if printf '%s' "$subject" | grep -qE '^[a-zA-Z]+(\([^)]*\))?!' || [[ "$body_l" == *"breaking change"* ]]; then
    is_breaking=1
  fi

  if (( is_breaking )); then
    breaking+=("$entry")
    continue
  fi

  case "$subj_l" in
    feat*|add*|new*) added+=("$entry") ;;
    fix*|hotfix*|bug*) fixed+=("$entry") ;;
    remove*|drop*|delete*) removed+=("$entry") ;;
    *) 
      case "$subj_l" in
        *"refactor"*|*"perf"*|*"docs"*|*"chore"*|*"ci"*|*"style"*|*"test"*) changed+=("$entry") ;;
        *) changed+=("$entry") ;;
      esac
      ;;
  esac
done

emit_section() {
  local title="$1"; shift
  local -a items=("$@")
  (( ${#items[@]} == 0 )) && return 0
  echo "### $title"
  echo
  for i in "${items[@]}"; do echo "$i"; done
  echo
}

OUT="$(mktemp)"
{
  echo "## [$VERSION] - $DATE"
  echo
  if [[ -n "$BASE" ]]; then
    echo "_Commits since \`$BASE\`._"
  else
    echo "_No previous tag found; covering the full history._"
  fi
  echo
  emit_section "Added" "${added[@]:-}"
  emit_section "Fixed" "${fixed[@]:-}"
  emit_section "Changed" "${changed[@]:-}"
  emit_section "Removed" "${removed[@]:-}"
  emit_section "⚠️ Breaking changes" "${breaking[@]:-}"
} > "$OUT"

if (( WRITE )); then
  if [[ -f CHANGELOG.md ]]; then
    { cat "$OUT"; echo; cat CHANGELOG.md; } > CHANGELOG.md.new
    mv CHANGELOG.md.new CHANGELOG.md
  else
    { echo "# Changelog"; echo; echo "All notable changes to this project."; echo; cat "$OUT"; } > CHANGELOG.md
  fi
  echo "wrote CHANGELOG.md" >&2
else
  cat "$OUT"
fi
rm -f "$OUT"
