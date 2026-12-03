#!/usr/bin/env bash
# Self-contained test: builds a temp git repo, asserts categorization + ranges.
set -euo pipefail
SCRIPT="/home/pupet/wealth-arena/agents/09-venture/projects/changelog-skill/claude-builders-bounty/skills/generate-changelog/changelog.sh"
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
cd "$TMP"
git init -q . && git config user.email t@t && git config user.name t
echo a > f && git add f && git commit -qm "feat: add login endpoint"
echo b >> f && git commit -qam "fix: correct null deref in parser"
echo c >> f && git commit -qam "refactor: simplify auth middleware"
echo d >> f && git commit -qam "remove deprecated /v1 route"

# 1) untagged repo: full history, all four categories present
OUT="$(bash "$SCRIPT" --dry-run)"
for cat in Added Fixed Changed Removed; do
  echo "$OUT" | grep -q "### $cat" || { echo "FAIL: no $cat"; exit 1; }
done
echo "$OUT" | grep -q 'add login endpoint' || { echo 'FAIL: commit missing'; exit 1; }

# 2) tagged range: only commits after the tag
git tag v0.1.0
echo e >> f && git commit -qam "feat: add rate limiting"
echo f >> f && git commit -qam "fix: retry on 429"
OUT="$(bash "$SCRIPT" --dry-run)"
echo "$OUT" | grep -q 'rate limiting'   || { echo 'FAIL: post-tag commit missing'; exit 1; }
echo "$OUT" | grep -q 'add login endpoint' && { echo 'FAIL: pre-tag commit leaked'; exit 1; }
echo "$OUT" | grep -q '### Removed' && { echo 'FAIL: Removed leaked into tag range'; exit 1; }

# 3) --since override
OUT="$(bash "$SCRIPT" --since HEAD~1 --dry-run)"
echo "$OUT" | grep -q 'retry on 429' || { echo 'FAIL: --since range wrong'; exit 1; }
echo "$OUT" | grep -q 'rate limiting' && { echo 'FAIL: --since range wrong'; exit 1; }

echo 'ALL TESTS PASSED'
