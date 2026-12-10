#!/usr/bin/env bash
set -e
# Generate a structured CHANGELOG.md from git history

LAST_TAG=\$(git describe --tags --abbrev=0 2>/dev/null || git rev-list --max-parents=0 HEAD)
echo "# Changelog" > CHANGELOG.md
echo "" >> CHANGELOG.md
echo "## Changes since "; git rev-parse --short HEAD >> CHANGELOG.md
echo "" >> CHANGELOG.md

echo "### Added" >> CHANGELOG.md
git log --pretty=format:"- %s (%h)" --grep="feat" --no-merges 2>/dev/null || true
echo "" >> CHANGELOG.md

echo "### Fixed" >> CHANGELOG.md
git log --pretty=format:"- %s (%h)" --grep="fix" --no-merges 2>/dev/null || true
echo "" >> CHANGELOG.md

echo "### Changed" >> CHANGELOG.md
git log --pretty=format:"- %s (%h)" --grep="refactor\|perf" --no-merges 2>/dev/null || true
echo "" >> CHANGELOG.md

echo "Generated successfully."
