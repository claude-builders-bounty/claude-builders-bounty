---
name: generate-changelog
description: Generate a structured CHANGELOG.md from git commits since the last tag.
---

# Generate Changelog

When the user invokes `/generate-changelog`:

1. Run `bash changelog.sh` from this skill directory (or repo root if `changelog.sh` is copied there).
2. Confirm `CHANGELOG.md` was written and show the `## [Unreleased]` section.
3. If there is no git tag yet, explain that all commits on the current branch are included.

## Categories

- **Added**: `feat:` / `feature:` commits
- **Fixed**: `fix:` commits
- **Changed**: `chore`, `docs`, `refactor`, `perf`, `test`, `ci`, `build`
- **Removed**: `remove` / `drop` / `delete` prefixes

## Requirements

- Works offline; uses only `git` and `bash`.
- Output path defaults to `CHANGELOG.md` in the repository root.