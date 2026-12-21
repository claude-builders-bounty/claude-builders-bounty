#!/usr/bin/env bash
# End-to-end test for ../changelog.sh against a scratch git repo with a tag.
# Run: bash tests/test_changelog.sh   (exits non-zero on any failure)
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
fail() { echo "FAIL: $1" >&2; exit 1; }
check() { # check <string> <desc>
  case "$OUT" in *"$1"*) echo "ok - $2" ;; *) fail "$2 (missing: $1)" ;; esac
}
check_absent() {
  case "$OUT" in *"$1"*) fail "$2 (unexpectedly present: $1)" ;; *) echo "ok - $2" ;; esac
}

cd "$TMP"
git init -q
git config user.email test@example.com
git config user.name "Changelog Test"
echo a > a.txt && git add . && git commit -qm "feat: initial import"
echo b > b.txt && git add . && git commit -qm "fix(parser): handle empty input"
git tag v0.1.0

echo c > c.txt && git add . && git commit -qm "feat(api): add GET /items endpoint"
echo d > d.txt && git add . && git commit -qm "fix: crash on empty config"
echo e > e.txt && git add . && git commit -qm "refactor(db): extract query helpers"
echo f > f.txt && git add . && git commit -qm "feat!: drop legacy v0 API"
echo g > g.txt && git add . && git commit -qm "remove old config loader"
echo h > h.txt && git add . && git commit -qm "tweak readme wording"

# Default mode: since last tag. Run from a subdirectory to prove cwd-independence.
mkdir -p sub/dir && cd sub/dir
bash "$SCRIPT_DIR/changelog.sh" --output "$TMP/CHANGELOG.md" 2>/dev/null
OUT="$(cat "$TMP/CHANGELOG.md")"

check "## [Unreleased]" "default header is Unreleased"
check "### Added" "Added section present"
check "add GET /items endpoint" "feat with scope categorised (scope stripped)"
check "drop legacy v0 API" "breaking feat text present"
check "**Breaking:** drop legacy v0 API" "breaking change flagged"
check "### Fixed" "Fixed section present"
check "crash on empty config" "fix categorised"
check "### Changed" "Changed section present"
check "extract query helpers" "refactor -> Changed"
check "tweak readme wording" "non-conventional commit -> Changed fallback"
check "### Removed" "Removed section present"
check "remove old config loader" "non-conventional remove -> Removed"
check_absent "initial import" "pre-tag commit excluded in default mode"
check_absent "handle empty input" "pre-tag fix excluded in default mode"

# Section order: Added before Fixed before Changed before Removed
ORDER="$(printf '%s' "$OUT" | grep '^### ' | tr '\n' ' ')"
[ "$ORDER" = "### Added ### Fixed ### Changed ### Removed " ] \
  || fail "section order wrong: $ORDER"
echo "ok - section order Added/Fixed/Changed/Removed"

# Release mode for an existing tag.
bash "$SCRIPT_DIR/changelog.sh" --tag v0.1.0 --output "$TMP/RELEASE.md" 2>/dev/null
OUT="$(cat "$TMP/RELEASE.md")"
check "## [0.1.0] -" "release header uses tag version + date"
check "initial import" "release range includes first commit"
check "handle empty input" "release range includes tagged fix"
check_absent "add GET /items endpoint" "release range excludes post-tag commits"

# --update prepends a new Unreleased section above existing release history.
echo i > "$TMP/i.txt" && cd "$TMP" && git add . && git commit -qm "feat: shiny new thing"
bash "$SCRIPT_DIR/changelog.sh" --update --output "$TMP/CHANGELOG.md" 2>/dev/null
OUT="$(cat "$TMP/CHANGELOG.md")"
check "shiny new thing" "--update includes newest commit"
check "## [Unreleased]" "--update keeps an Unreleased section"

echo "ALL TESTS PASSED"
