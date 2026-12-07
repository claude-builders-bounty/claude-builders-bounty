#!/usr/bin/env bash
#
# test.sh — test suite for changelog.sh
#
# Builds a scratch repo with known commits (conventional + non-conventional,
# breaking markers, a merge commit), runs the generator, and asserts every
# commit lands in the right Keep a Changelog section. Also covers: section
# ordering, --since override, idempotent re-runs, no-tag repos, insertion
# into an existing CHANGELOG.md (preamble + old sections preserved), and
# the empty-range no-op.
#
# Usage: bash test.sh
# Exit:  0 when all checks pass, 1 otherwise.

set -u

DIR="$(cd "$(dirname "$0")" && pwd)"
GEN="$DIR/changelog.sh"
PASS=*** FAIL=0

ok()  { PASS=*** echo "  ok   - $1"; }
bad() { FAIL=$((FAIL + 1)); echo "  FAIL - $1"; }

# assert a substring inside a named section of $OUT
assert_in() { # $1=section $2=substring
  local sec
  sec="$(printf '%s\n' "$OUT" | awk -v s="### $1" '$0 == s { f = 1; next } /^#{2,3} / { f = 0 } f')"
  if printf '%s\n' "$sec" | grep -qF -- "$2"; then
    ok "«$2» → $1"
  else
    bad "«$2» missing from $1 (section content: ${sec:-<empty>})"
  fi
}

assert_not() { # $1=substring (must not appear anywhere)
  if printf '%s\n' "$OUT" | grep -qF -- "$1"; then
    bad "«$1» should NOT appear"
  else
    ok "«$1» absent"
  fi
}

# ------------------------------------------------------- build the repo ---
T="$(mktemp -d "${TMPDIR:-/tmp}/cl-test.XXXXXX")"
cd "$T"
git init -q
git config user.email "test@example.com"
git config user.name "Test"
c() {
  if [ $# -ge 2 ]; then
    git commit -q --allow-empty -m "$1" -m "$2"
  else
    git commit -q --allow-empty -m "$1"
  fi
}

c "chore: init"
git tag v0.1.0
c "feat: add user auth"
c "fix(auth): resolve token expiry"
c "feat!: drop Node 14 support"
c "refactor: simplify parser"
c "perf: cache lookups"
c "remove: legacy API"
c "docs: update README"
c "add dark mode"
c "fix the crash"
c "feat: breaking via body" "BREAKING CHANGE: api moved to v2"

# a merge commit (must be skipped) with a real commit on the side branch
git checkout -qb side
c "feat: side branch work"
git checkout -q master 2>/dev/null || git checkout -q main
git merge -q --no-ff side -m "merge: side branch"

# ------------------------------------------------------------ assertions ---
echo "== categorization (commits since v0.1.0) =="
OUT="$(bash "$GEN" --dry-run 2>/dev/null)"

assert_in "Added"   "add user auth"
assert_in "Fixed"   "resolve token expiry"
assert_in "Added"   "drop Node 14 support"
assert_in "Added"   "⚠️ BREAKING: drop Node 14 support"
assert_in "Changed" "simplify parser"
assert_in "Changed" "cache lookups"
assert_in "Removed" "legacy API"
assert_in "Changed" "update README"
assert_in "Added"   "dark mode"
assert_in "Fixed"   "the crash"
assert_in "Added"   "⚠️ BREAKING: breaking via body"
assert_in "Added"   "side branch work"
assert_not "merge: side branch"

echo "== section order & header =="
if printf '%s\n' "$OUT" | grep -q '^## \[Unreleased\] - '; then
  ok "header is [Unreleased] (a tag exists)"
else
  bad "missing [Unreleased] header"
fi
pos_added="$(printf '%s\n' "$OUT" | grep -n '^### Added' | head -1 | cut -d: -f1 || true)"
pos_fixed="$(printf '%s\n' "$OUT" | grep -n '^### Fixed' | head -1 | cut -d: -f1 || true)"
pos_changed="$(printf '%s\n' "$OUT" | grep -n '^### Changed' | head -1 | cut -d: -f1 || true)"
pos_removed="$(printf '%s\n' "$OUT" | grep -n '^### Removed' | head -1 | cut -d: -f1 || true)"
if [ -n "$pos_added" ] && [ -n "$pos_fixed" ] && [ -n "$pos_changed" ] && [ -n "$pos_removed" ] \
   && [ "$pos_added" -lt "$pos_fixed" ] && [ "$pos_fixed" -lt "$pos_changed" ] && [ "$pos_changed" -lt "$pos_removed" ]; then
  ok "sections ordered Added < Fixed < Changed < Removed"
else
  bad "section order wrong (added=$pos_added fixed=$pos_fixed changed=$pos_changed removed=$pos_removed)"
fi

echo "== --since override =="
OUT_SINCE="$(bash "$GEN" --since v0.1.0 --dry-run 2>/dev/null)"
if [ "$OUT_SINCE" = "$OUT" ]; then
  ok "--since v0.1.0 matches default range"
else
  bad "--since v0.1.0 output differs from default"
fi

echo "== idempotent re-run =="
bash "$GEN" --output CL.md >/dev/null 2>&1
second="$(bash "$GEN" --output CL.md 2>&1 >/dev/null)"
if printf '%s' "$second" | grep -q "no-op"; then
  ok "second run is a no-op"
else
  bad "second run not a no-op: $second"
fi

echo "== existing CHANGELOG.md is respected =="
printf '# Changelog\n\npreamble line kept here\n\n## [0.9.0] - 2020-01-01\n\n### Added\n\n- old thing\n' > CL2.md
bash "$GEN" --output CL2.md >/dev/null 2>&1
if grep -q "preamble line kept here" CL2.md; then ok "preamble preserved"; else bad "preamble lost"; fi
if grep -q "old thing" CL2.md; then ok "old section preserved"; else bad "old section lost"; fi
ln="$(grep -n '^## \[Unreleased\]' CL2.md | head -1 | cut -d: -f1 || true)"
lo="$(grep -n '^## \[0.9.0\]' CL2.md | head -1 | cut -d: -f1 || true)"
if [ -n "$ln" ] && [ -n "$lo" ] && [ "$ln" -lt "$lo" ]; then
  ok "new section inserted above the old one"
else
  bad "insertion position wrong (new=$ln old=$lo)"
fi

echo "== repo without tags =="
T2="$(mktemp -d "${TMPDIR:-/tmp}/cl-test2.XXXXXX")"
cd "$T2"
git init -q
git config user.email "test@example.com"
git config user.name "Test"
git commit -q --allow-empty -m "feat: first thing"
git commit -q --allow-empty -m "fix: second thing"
OUT2="$(bash "$GEN" --dry-run 2>/dev/null)"
if printf '%s\n' "$OUT2" | grep -q '^## \[0.1.0\] - '; then
  ok "no-tag repo defaults to [0.1.0] with full history"
else
  bad "no-tag repo header wrong"
fi
if printf '%s\n' "$OUT2" | awk -v s="### Added" '$0 == s { f = 1; next } /^#{2,3} / { f = 0 } f' | grep -qF "first thing"; then
  ok "«first thing» → Added (no-tag repo)"
else
  bad "no-tag repo categorization wrong"
fi

echo "== empty range is a no-op =="
T3="$(mktemp -d "${TMPDIR:-/tmp}/cl-test3.XXXXXX")"
cd "$T3"
git init -q
git config user.email "test@example.com"
git config user.name "Test"
git commit -q --allow-empty -m "feat: only commit"
git tag v1.0.0
msg3="$(bash "$GEN" --dry-run 2>&1 >/dev/null)"
if printf '%s' "$msg3" | grep -q "nothing to add"; then
  ok "empty range → «nothing to add»"
else
  bad "empty range message wrong: $msg3"
fi

# ---------------------------------------------------------------- report ---
cd /
rm -rf "$T" "$T2" "$T3"
echo ""
echo "== $PASS passed, $FAIL failed =="
[ "$FAIL" -eq 0 ]