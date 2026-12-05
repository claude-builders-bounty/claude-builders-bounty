#!/usr/bin/env bash
# Smoke test for changelog.sh
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
# Build a tiny repo with a tag and a few commits
cd "$TMP"
git init -q
git config user.email t@t.com
git config user.name t
echo a > a.txt && git add a.txt && git commit -q -m "feat: initial feature"
git tag v1.0.0
echo b > b.txt && git add b.txt && git commit -q -m "fix: handle null input"
echo c > c.txt && git add c.txt && git commit -q -m "refactor: simplify parser"
echo d > d.txt && git add d.txt && git commit -q -m "remove: deprecated helper"
bash "$DIR/changelog.sh" "$TMP" "$TMP/CHANGELOG.md"
# Assertions
grep -q "# Changelog" "$TMP/CHANGELOG.md"
grep -q "### Added" "$TMP/CHANGELOG.md"
grep -q "### Fixed" "$TMP/CHANGELOG.md"
grep -q "### Changed" "$TMP/CHANGELOG.md"
grep -q "### Removed" "$TMP/CHANGELOG.md"
grep -q "handle null input" "$TMP/CHANGELOG.md"
grep -q "simplify parser" "$TMP/CHANGELOG.md"
echo "All changelog smoke tests passed."
