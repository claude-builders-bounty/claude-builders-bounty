#!/usr/bin/env bash
set -euo pipefail
script="$(cd "$(dirname "$0")" && pwd)/changelog.sh"
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
cd "$tmp"
git init -q
git config user.email test@example.invalid
git config user.name Test
git config commit.gpgsign false
git config tag.gpgsign false
commit() { git commit -q --allow-empty -m "$1"; }

commit "Initial import"
bash "$script"
grep -q 'Initial import' CHANGELOG.md
git tag v1
bash "$script"
grep -q 'No changes' CHANGELOG.md
commit "feat(cli): add export"
commit "fix!: handle empty files"
commit "refactor: rename module"
commit "remove: old flag"
printf '# Release notes\n\n## v1\n\nKeep this text.\n' > CHANGELOG.md
bash "$script"
for heading in Added Fixed Changed Removed; do
    grep -A2 "^### $heading$" CHANGELOG.md | grep -q '^- '
done
grep -q 'Keep this text.' CHANGELOG.md
if grep -q 'Initial import' CHANGELOG.md; then exit 1; fi
cp CHANGELOG.md first
bash "$script"
cmp first CHANGELOG.md
git tag -a v2 -m "Release"
commit 'fix: escape <script> and [links](url)'
bash "$script"
grep -Fq '\<script\>' CHANGELOG.md
if grep -q 'old flag' CHANGELOG.md; then exit 1; fi
grep -q 'Keep this text.' CHANGELOG.md
printf '<!-- changelog:start -->\n' > CHANGELOG.md
cp CHANGELOG.md first
if bash "$script"; then exit 1; fi
cmp first CHANGELOG.md
echo "All changelog tests passed."
