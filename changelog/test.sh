#!/usr/bin/env bash
set -eu
script="$PWD/changelog.sh"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cd "$tmp"
git init -q
git config user.name Test
git config user.email tests@example.invalid
commit(){ git commit -q --allow-empty -m "$1"; }
commit "initial"
bash "$script"
grep -q initial CHANGELOG.md
git tag v1
printf '# Changelog\n\n## v1\n\nOriginal notes\n' > CHANGELOG.md
for subject in 'feat(api): add receipts' 'fix: reject repeated orders' 'refactor!: simplify handler' 'chore: remove deprecated flag'; do commit "$subject"; done
bash "$script"
cp CHANGELOG.md check
bash "$script"
cmp check CHANGELOG.md
for word in Added Fixed Changed Removed 'Original notes'; do grep -q "$word" CHANGELOG.md; done
! grep -q initial CHANGELOG.md || exit 1
cat CHANGELOG.md
git tag v2
bash "$script"
grep -q 'No unreleased changes' CHANGELOG.md
echo 'PASS: tags, four groups, old notes, repeat runs, no changes'
cd "$(dirname "$script")"
bash changelog.sh --preview history.json | diff -u SAMPLE.md -
echo "PASS: GitHub history matches sample"
