#!/usr/bin/env bash
set -euo pipefail
script="$(cd "$(dirname "$0")" && pwd)/changelog.sh"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cd "$tmp"
git init -q
commit(){ git -c user.name=Test -c user.email=test@example.org commit -qm "$1" --allow-empty; }
commit "old history"
bash "$script"
grep -q 'old history' CHANGELOG.md
git tag v1
bash "$script"
grep -q 'No changes yet' CHANGELOG.md
for msg in 'feat(ui): new screen' 'fix: broken link' 'refactor: cleanup' 'remove: old screen'; do commit "$msg"; done
echo 'Prior release notes' >> CHANGELOG.md
bash "$script"
for category in Added Fixed Changed Removed; do grep -q "^### $category$" CHANGELOG.md; done
grep -A2 "^### Added$" CHANGELOG.md | grep -q "feat(ui): new screen"
grep -A2 "^### Fixed$" CHANGELOG.md | grep -q "fix: broken link"
grep -A2 "^### Changed$" CHANGELOG.md | grep -q "refactor: cleanup"
grep -A2 "^### Removed$" CHANGELOG.md | grep -q "remove: old screen"
if grep -q 'old history' CHANGELOG.md; then exit 1; fi
grep -q 'Prior release notes' CHANGELOG.md
cp CHANGELOG.md before
bash "$script"
cmp before CHANGELOG.md
echo PASS
base=$(git branch --show-current)
git switch -qc feature
commit "feat: merged feature"
git switch -q "$base"
git -c user.name=Test -c user.email=test@example.org merge -q --no-ff feature -m "merge wrapper"
bash "$script"
grep -q 'feat: merged feature' CHANGELOG.md
if grep -qE 'merge wrapper|old history' CHANGELOG.md; then exit 1; fi
echo "Merge test passed"
