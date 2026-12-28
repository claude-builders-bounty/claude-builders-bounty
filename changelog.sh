#!/bin/bash
# Generate CHANGELOG.md from git history since last tag

LAST_TAG=$(git describe --tags --abbrev=0 2>/dev/null || echo "$(git rev-list --max-parents=0 HEAD)")
COMMITS=$(git log $LAST_TAG..HEAD --pretty=format:"%s")

{ 
  echo "# Changelog"
  echo "## Added"
  echo "$COMMITS" | grep -i "feat\|add" | sed 's/^/- /'
  echo "## Fixed"
  echo "$COMMITS" | grep -i "fix\|bug" | sed 's/^/- /'
  echo "## Changed"
  echo "$COMMITS" | grep -i "refactor\|style" | sed 's/^/- /'
  echo "## Removed"
  echo "$COMMITS" | grep -i "remove\|delete" | sed 's/^/- /'
} > CHANGELOG.md
echo "CHANGELOG.md generated successfully."