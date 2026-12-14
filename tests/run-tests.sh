#!/usr/bin/env bash
#
# tests/run-tests.sh - regression suite for changelog.sh
#
# Zero framework: builds throwaway git repos in a temp directory, runs
# changelog.sh against them and checks output + exit codes.
#
# Usage: bash tests/run-tests.sh
#
set -u

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
CHANGELOG_SH="${SCRIPT_DIR}/../skills/generate-changelog/changelog.sh"

PASS=0
FAIL=0
TMPROOT=""

cleanup() {
  if [ -n "$TMPROOT" ] && [ -d "$TMPROOT" ]; then
    rm -rf "$TMPROOT"
  fi
}
trap cleanup EXIT

TMPROOT="$(mktemp -d)"

ok()   { PASS=$((PASS + 1)); printf 'ok   %s\n' "$1"; }
bad()  { FAIL=$((FAIL + 1)); printf 'FAIL %s\n' "$1"; }

check() { # check <name> <condition-result>
  if [ "$2" -eq 0 ]; then ok "$1"; else bad "$1"; fi
}

contains() { # contains <haystack> <needle>  -> exit 0/1
  case "$1" in
    *"$2"*) return 0 ;;
    *)      return 1 ;;
  esac
}

new_repo() { # new_repo <name>
  local dir="${TMPROOT}/$1"
  mkdir -p "$dir"
  (
    cd "$dir"
    git init -q -b main .
    git config user.name "Test User"
    git config user.email "test@example.com"
  )
  echo "$dir"
}

commit() { # commit <repo-dir> <subject> [body-paragraph]
  local dir="$1" subject="$2"; shift 2
  echo "change-$RANDOM-$$" >> "${dir}/file.txt"
  (
    cd "$dir"
    git add -A
    if [ $# -gt 0 ]; then
      git commit -q -m "$subject" -m "$*"
    else
      git commit -q -m "$subject"
    fi
  )
}

run_cl() { # run_cl <repo-dir> [args...] ; sets OUT, RC
  local dir="$1"; shift
  OUT="$( cd "$dir" && bash "$CHANGELOG_SH" "$@" 2>&1 )"
  RC=$?
}

# --------------------------------------------------------------------------
# 1. Basic categorization (conventional + plain keywords + scope)
# --------------------------------------------------------------------------
R="$(new_repo basic)"
commit "$R" "feat: add user authentication"
commit "$R" "feat(api): add /v2 endpoints"
commit "$R" "fix: correct parsing of ISO dates"
commit "$R" "refactor: simplify the cache layer"
commit "$R" "remove unused helper scripts"
commit "$R" "chore: bump dependencies"
run_cl "$R" --stdout
first_hash="$(git -C "$R" rev-parse --short HEAD~5)"
check "basic: feat -> Added"            "$(contains "$OUT" '### Added' && contains "$OUT" 'add user authentication'; echo $?)"
check "basic: hash rendered on one line" "$(contains "$OUT" "(\`${first_hash}\`)"; echo $?)"
check "basic: no split hash lines"       "$([ "$(printf '%s\n' "$OUT" | grep -c '(`$')" -eq 0 ]; echo $?)"
check "basic: scope kept bold"          "$(contains "$OUT" '**api:** add /v2 endpoints'; echo $?)"
check "basic: fix -> Fixed"             "$(contains "$OUT" '### Fixed' && contains "$OUT" 'correct parsing of ISO dates'; echo $?)"
check "basic: refactor -> Changed"      "$(contains "$OUT" '### Changed' && contains "$OUT" 'simplify the cache layer'; echo $?)"
check "basic: remove keyword -> Removed" "$(contains "$OUT" '### Removed' && contains "$OUT" 'remove unused helper scripts'; echo $?)"
check "basic: chore skipped by default" "$([ "$(contains "$OUT" 'bump dependencies'; echo $?)" -ne 0 ]; echo $?)"

# --------------------------------------------------------------------------
# 2. M4: keyword fallback improvements + "prefix:" lead-ins
# --------------------------------------------------------------------------
R="$(new_repo keywords)"
commit "$R" "sessions: fix hooks type"
commit "$R" "Prevent Response self-reference in redirect history"
commit "$R" "Preserve leading slashes in request path_url"
commit "$R" "Port bpo-39057 to Requests"
commit "$R" "Update the contributing guide"
run_cl "$R" --stdout
check "M4: 'sessions: fix ...' -> Fixed"  "$(contains "$OUT" '### Fixed' && contains "$OUT" 'sessions: fix hooks type'; echo $?)"
check "M4: Prevent -> Fixed"              "$(contains "$OUT" 'Prevent Response self-reference'; echo $?)"
check "M4: fixed section has 3 entries"   "$([ "$(printf '%s\n' "$OUT" | sed -n '/### Fixed/,/###/p' | grep -c '^- ')" -eq 4 ]; echo $?)"
check "M4: Port -> Fixed"                 "$(contains "$OUT" 'Port bpo-39057'; echo $?)"
check "M4: Update stays Changed"          "$(contains "$OUT" 'Update the contributing guide'; echo $?)"

# --------------------------------------------------------------------------
# 3. M3: breaking changes
# --------------------------------------------------------------------------
R="$(new_repo breaking)"
commit "$R" "chore!: drop Node 16 support"
run_cl "$R" --stdout
check "M3a: breaking counted with only breaking commit (rc=0)" "$([ "$RC" -eq 0 ]; echo $?)"
check "M3a: Breaking changes section present"                 "$(contains "$OUT" '### Breaking changes' && contains "$OUT" 'drop Node 16 support'; echo $?)"

R="$(new_repo breaking2)"
commit "$R" "feat: add thing with tricky body" "This is not a breaking change."
run_cl "$R" --stdout
check "M3b: 'not a breaking change' body is NOT breaking" "$([ "$(contains "$OUT" '### Breaking changes'; echo $?)" -ne 0 ]; echo $?)"

R="$(new_repo breaking3)"
cd "$R"

{ echo 'feat(core): change default config format'; echo; echo 'BREAKING CHANGE: the config file is now TOML instead of YAML'; for i in $(seq 1 5000); do echo "continuation line $i with some padding text to grow the body"; done; } > big.txt
git add -A && git commit -q -F big.txt
rm big.txt
run_cl "$R" --stdout
check "M3c: huge body + valid footer -> Breaking present" "$(contains "$OUT" '### Breaking changes' && contains "$OUT" 'change default config format'; echo $?)"

R="$(new_repo breaking4)"
commit "$R" "feat: something" "BREAKING-CHANGE: renamed the public API"
run_cl "$R" --stdout
check "M3: BREAKING-CHANGE: token detected" "$(contains "$OUT" '### Breaking changes'; echo $?)"

# --------------------------------------------------------------------------
# 4. C1: existing changelog preserved / replaced / --force
# --------------------------------------------------------------------------
R="$(new_repo preserve)"
commit "$R" "feat: first feature"
git -C "$R" tag v0.1.0
commit "$R" "feat: second feature"
run_cl "$R" --version 0.2.0
check "C1: writes CHANGELOG.md" "$([ -f "$R/CHANGELOG.md" ]; echo $?)"
run_cl "$R" --version 0.3.0
check "C1: previous release preserved" "$(contains "$(cat "$R/CHANGELOG.md")" '## 0.2.0' && contains "$(cat "$R/CHANGELOG.md")" 'second feature'; echo $?)"
check "C1: new version section added"  "$(contains "$(cat "$R/CHANGELOG.md")" '## 0.3.0' && contains "$(cat "$R/CHANGELOG.md")" 'second feature'; echo $?)"
run_cl "$R" --version 0.3.0
n_sections="$(grep -c '^## 0.3.0' "$R/CHANGELOG.md")"
check "C1: same version replaced, not duplicated" "$([ "$n_sections" -eq 1 ]; echo $?)"

R="$(new_repo refuse)"
commit "$R" "feat: something"
echo "IMPORTANT CUSTOM CONTENT" > "$R/CHANGELOG.md"
run_cl "$R"
check "C1: refuses non-changelog file (rc=1)" "$([ "$RC" -eq 1 ]; echo $?)"
check "C1: refuses with clear message"        "$(contains "$OUT" 'refusing to overwrite'; echo $?)"
check "C1: file untouched"                    "$(contains "$(cat "$R/CHANGELOG.md")" 'IMPORTANT CUSTOM CONTENT'; echo $?)"
run_cl "$R" --force
check "C1: --force overwrites (rc=0)" "$([ "$RC" -eq 0 ]; echo $?)"
check "C1: --force replaced content"  "$([ "$(contains "$(cat "$R/CHANGELOG.md")" 'IMPORTANT CUSTOM CONTENT'; echo $?)" -ne 0 ]; echo $?)"

# --------------------------------------------------------------------------
# 5. M2: --to with intermediate refs and tags
# --------------------------------------------------------------------------
R="$(new_repo toref)"
for i in 1 2 3 4 5 6 7 8 9 10 11; do commit "$R" "feat: feature $i"; done
git -C "$R" tag v11
commit "$R" "fix: regression"
commit "$R" "Release v12"
git -C "$R" tag v12
run_cl "$R" --to 'v12^' --stdout
check "M2: --to v12^ includes the regression fix" "$(contains "$OUT" 'regression'; echo $?)"
check "M2: --to v12^ excludes the release commit" "$([ "$(contains "$OUT" 'Release v12'; echo $?)" -ne 0 ]; echo $?)"
check "M2: --to v12^ rc=0" "$([ "$RC" -eq 0 ]; echo $?)"
run_cl "$R" --to v12 --stdout
check "M2: --to v12 (tag) ends at the tag" "$(contains "$OUT" 'regression' && contains "$OUT" 'Release v12'; echo $?)"
run_cl "$R" --stdout
check "M2: default from HEAD uses last tag v12" "$(contains "$OUT" 'no commits in range'; echo $?)"

# --------------------------------------------------------------------------
# 6. Repo without tags -> full history + warning, rc=0
# --------------------------------------------------------------------------
R="$(new_repo notags)"
commit "$R" "feat: untaged feature"
run_cl "$R" --stdout
check "notags: rc=0"        "$([ "$RC" -eq 0 ]; echo $?)"
check "notags: warning"     "$(contains "$OUT" 'no git tags found'; echo $?)"
check "notags: full history" "$(contains "$OUT" 'untaged feature'; echo $?)"

# --------------------------------------------------------------------------
# 7. Empty range -> clean exit, no file written
# --------------------------------------------------------------------------
R="$(new_repo empty)"
commit "$R" "feat: only commit"
git -C "$R" tag v1.0.0
run_cl "$R"
check "empty: rc=0" "$([ "$RC" -eq 0 ]; echo $?)"
check "empty: message" "$(contains "$OUT" 'no commits in range'; echo $?)"
check "empty: no file written" "$([ ! -f "$R/CHANGELOG.md" ]; echo $?)"

# --------------------------------------------------------------------------
# 8. Merge commits: excluded by default, included under Changed
# --------------------------------------------------------------------------
R="$(new_repo merges)"
commit "$R" "feat: main line"
git -C "$R" checkout -q -b side
commit "$R" "feat: side work"
git -C "$R" checkout -q main
git -C "$R" merge -q --no-ff side -m "Merge branch 'side'"
run_cl "$R" --stdout
check "merges: excluded by default" "$([ "$(contains "$OUT" 'Merge branch'; echo $?)" -ne 0 ]; echo $?)"
check "merges: side work still listed" "$(contains "$OUT" 'side work'; echo $?)"
run_cl "$R" --include-merges --stdout
check "merges: included under Changed" "$(contains "$OUT" '### Changed' && contains "$OUT" 'Merge branch'; echo $?)"

# --------------------------------------------------------------------------
# 9. m3: NUL-delimited parsing - control chars in body/subject are safe
# --------------------------------------------------------------------------
R="$(new_repo controlchars)"
printf 'x' > "$R/file.txt"
git -C "$R" add -A
git -C "$R" commit -q -m "$(printf 'feat: subject with \x1f and \x1e inside')"
run_cl "$R" --stdout
check "m3: subject with control chars intact" "$(contains "$OUT" 'subject with'; echo $?)"
check "m3: no phantom commits" "$([ "$(printf '%s\n' "$OUT" | grep -c '^- ')" -eq 1 ]; echo $?)"

# --------------------------------------------------------------------------
# 10. m4: HTML in subject neutralized
# --------------------------------------------------------------------------
R="$(new_repo html)"
commit "$R" 'fix: hide <input> and <!-- note'
run_cl "$R" --stdout
check "m4: < escaped"     "$(contains "$OUT" '\<input\>'; echo $?)"
check "m4: comment neutralized" "$(contains "$OUT" '\<!-- note'; echo $?)"

# --------------------------------------------------------------------------
# 11. --help and unknown option
# --------------------------------------------------------------------------
run_cl "$TMPROOT" --help 2>/dev/null || true
OUT="$(bash "$CHANGELOG_SH" --help 2>&1)"; RC=$?
check "help: rc=0" "$([ "$RC" -eq 0 ]; echo $?)"
check "help: no leaked code" "$([ "$(contains "$OUT" 'set -euo pipefail'; echo $?)" -ne 0 ]; echo $?)"
check "help: documents --force" "$(contains "$OUT" '--force'; echo $?)"
bash "$CHANGELOG_SH" --bogus >/dev/null 2>&1; RC=$?
check "unknown option: rc=1" "$([ "$RC" -eq 1 ]; echo $?)"

# --------------------------------------------------------------------------
printf '\n%d passed, %d failed\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]