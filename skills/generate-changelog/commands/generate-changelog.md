---
description: Generate a structured CHANGELOG.md from commits since the last git tag (Added / Fixed / Changed / Removed)
allowed-tools: Bash(bash skills/generate-changelog/changelog.sh *), Bash(python3 skills/generate-changelog/changelog.py *), Bash(git *), Read, Edit, Write
---

Run `bash skills/generate-changelog/changelog.sh --output ${1:-CHANGELOG.md}` from the repo root, then follow the steps in `skills/generate-changelog/SKILL.md`: re-verify categorization of commits that fell into `Changed` by checking their diffs, tighten the wording, and rename `[Unreleased]` to the version being released if a release was requested. Review the generated draft before release; the tool does not merge into an existing historical changelog.
