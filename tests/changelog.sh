#!/usr/bin/env bash
set -euo pipefail
script="$(cd "$(dirname "$0")/.." && pwd)/changelog.sh"
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
git init -q "$d/test repo"
cd "$d/test repo"
git config user.name Tester
git config user.email test@example.org
commit() { git -c commit.gpgsign=false commit -qm "$1" --allow-empty; }
run() { bash "$script"; }
commit 'first commit'
run
grep -Fq 'first commit' CHANGELOG.md
git tag v1
run
grep -Fq 'No changes.' CHANGELOG.md
commit 'feat(ui): add panel'
commit 'fix(api)!: retry'
commit 'remove: old menu'
commit 'docs: <sample> [text]'
run
for group in Added Fixed Changed Removed; do grep -qx "### $group" CHANGELOG.md; done
grep -Fq '&lt;sample&gt; \[text\]' CHANGELOG.md
if grep -q 'first commit' CHANGELOG.md; then exit 1; fi
printf '\n## v1\n\nManual notes\n' >> CHANGELOG.md
cp CHANGELOG.md before
run
cmp before CHANGELOG.md
git tag -a v2 -m release
commit 'fix: regression'
run
grep -q 'Manual notes' CHANGELOG.md
grep -q 'regression' CHANGELOG.md
if grep -q 'retry' CHANGELOG.md; then exit 1; fi
echo 'Keep me' > CHANGELOG.md
if run 2>/dev/null; then exit 1; fi
grep -qx 'Keep me' CHANGELOG.md
echo '<!-- changelog:start -->' >> CHANGELOG.md
if run 2>/dev/null; then exit 1; fi
git clone -q --depth=1 "file://$PWD" "$d/shallow"
cd "$d/shallow"
if run 2>/dev/null; then exit 1; fi
cd "$d/test repo"
printf '<!-- changelog:start -->\n<!-- changelog:end -->\n<!-- changelog:start -->\n<!-- changelog:end -->\n' > CHANGELOG.md
cp CHANGELOG.md before
if run 2>/dev/null; then exit 1; fi
cmp before CHANGELOG.md
mv CHANGELOG.md manual.md
ln -s manual.md CHANGELOG.md
if run 2>/dev/null; then exit 1; fi
cmp before manual.md
echo PASS
