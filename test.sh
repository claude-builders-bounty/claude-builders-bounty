#!/usr/bin/env bash
set -eu
tool="$(cd "$(dirname "$0")" && pwd)/changelog.sh"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cd "$tmp"
git init -q
commit(){ git -c user.name=Test -c user.email=test@example.org commit --allow-empty -qm "$1"; }
commit 'old'
bash "$tool" --stdout | grep -q old
git tag v1
bash "$tool" --stdout | grep -q 'No changes'
for msg in 'feat(ui): toolbar' 'fix!: quotes' 'refactor: config' 'remove: <old-api>'; do commit "$msg"; done
printf '# Changelog\n\n## v1\nKeep this\n' > CHANGELOG.md
bash "$tool"
cp CHANGELOG.md expected
bash "$tool"
cmp expected CHANGELOG.md
for s in Added Fixed Changed Removed; do grep -q "^### $s" CHANGELOG.md; done
grep -q 'Keep this' CHANGELOG.md
! grep -q '^- old ' CHANGELOG.md || exit 1
printf '## [Unreleased]\nHand written' > CHANGELOG.md
if bash "$tool" 2>/dev/null; then exit 1; fi
grep -q 'Hand written' CHANGELOG.md
printf '# Changelog\r\n\r\n## v1\r\nOriginal\r\n' > CHANGELOG.md
bash "$tool"
python3 -c 'from pathlib import Path; s=Path("CHANGELOG.md").read_bytes(); assert b"\n" not in s.replace(b"\r\n",b""); assert s.endswith(b"Original\r\n")'
git -c user.name=Test -c user.email=test@example.org tag -a v2 -m release
commit 'fix(cli): preserve line endings'
bash "$tool" --stdout > preview
grep -q 'preserve line endings' preview
if grep -q 'toolbar' preview; then exit 1; fi
mv CHANGELOG.md prior.md
ln -s prior.md CHANGELOG.md
if bash "$tool" 2>/dev/null; then exit 1; fi
test -L CHANGELOG.md
echo PASS
