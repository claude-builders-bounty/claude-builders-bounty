---
name: generate-changelog
description: Generate a structured CHANGELOG.md categorized into Added, Fixed, Changed, and Removed from git history since the latest tag.
---

# `/generate-changelog`

Generate or update `CHANGELOG.md` from recent git commits since the most recent git tag.

## Instructions
1. Run the bundled generator script in the repository root:
   ```bash
   bash ~/.claude/skills/generate-changelog/changelog.sh CHANGELOG.md
   ```
2. Review the generated `Added`, `Fixed`, `Changed`, and `Removed` sections in `CHANGELOG.md` and stage the updated file if preparing a release commit.
