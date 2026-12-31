---
name: changelog-generator
description: Generate a structured CHANGELOG.md from git history following Keep a Changelog.
---

# Changelog Generator Skill

## When to use
Use when the user asks to generate, update, or rebuild a CHANGELOG from git history.

## Steps
1. Run: git log --pretty=format:'%h|%ad|%s' --date=short
2. Group commits by Conventional Commit type: feat->Added, fix->Fixed, perf/refactor->Changed, docs->Documentation, chore->Chores, breaking(!)->Breaking.
3. Deduplicate and strip prefixes. Sort newest first inside each section.
4. Output in Keep a Changelog format with Unreleased or given version+date.
5. Skip merge commits and chore: release noise.
6. If asked, write to CHANGELOG.md preserving previous entries.

## Output format
## [version] - YYYY-MM-DD
### Added
- feature
### Fixed
- fix