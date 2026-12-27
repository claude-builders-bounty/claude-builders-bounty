#!/usr/bin/env bash
set -euo pipefail
script="$(cd "$(dirname "$0")" && pwd)/changelog.sh"
dir=$(mktemp -d)
trap 'rm -rf "$dir"' EXIT
cd "$dir"
git init -q
commit() { git -c user.name=Test -c user.email=test@example.invalid -c commit.gpgsign=false commit -q --allow-empty -m "$1"; }
commit 'old commit'
bash "$script"
grep -q 'old commit' CHANGELOG.md
git tag v1
bash "$script"
grep -q 'No changes' CHANGELOG.md
commit 'feat(ui)!: mobile view'
commit 'fix: A & B <test>'
commit 'docs: usage'
commit 'refactor(api): remove old route'
echo '## v1' >> CHANGELOG.md
bash "$script"
grep -E '^### |^- |^## v1' CHANGELOG.md | sed 's/ (`[0-9a-f]*`)$//' > actual
diff -u - actual <<'EXPECTED'
### Added
- feat(ui)!: mobile view
### Fixed
- fix: A &amp; B &lt;test&gt;
### Changed
- docs: usage
### Removed
- refactor(api): remove old route
## v1
EXPECTED
cp CHANGELOG.md expected
bash "$script"
cmp expected CHANGELOG.md
echo 'handwritten' > CHANGELOG.md
if bash "$script" 2>/dev/null; then exit 1; fi
grep -qx handwritten CHANGELOG.md
echo PASS
