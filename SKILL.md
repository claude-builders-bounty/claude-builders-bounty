---
name: generate-changelog
description: "Generate a structured CHANGELOG.md from git history since the last tag."
version: 1.0.0
---

# Generate Changelog Skill

A Claude Code skill that generates a structured `CHANGELOG.md` from a project's git history.

## Usage

```
/generate-changelog
```

## What it does

1. Finds the most recent git tag (or the first commit if no tag exists)
2. Lists all commits since that tag
3. Auto-categorizes each commit into: **Added** / **Fixed** / **Changed** / **Removed**
4. Writes a properly formatted `CHANGELOG.md` following Keep a Changelog conventions
5. Includes a "Unreleased" section for commits after the latest tag

## Categorization rules

Commits are categorized based on conventional commit prefixes and keywords:

| Category | Keywords |
|----------|----------|
| **Added** | `feat`, `add`, `new`, `create`, `implement`, `introduce` |
| **Fixed** | `fix`, `bug`, `patch`, `resolve`, `correct` |
| **Changed** | `change`, `modify`, `update`, `alter`, `adjust`, `refactor` |
| **Removed** | `remove`, `delete`, `drop`, `eliminate`, `unset` |

Commits without matching keywords go under **Changed**.

## Output format

```markdown
# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- Description of new feature ([commit hash](https://github.com/owner/repo/commit/hash))

### Fixed
- Description of bug fix ([commit hash](https://github.com/owner/repo/commit/hash))

### Changed
- Description of modification ([commit hash](https://github.com/owner/repo/commit/hash))

### Removed
- Description of removal ([commit hash](https://github.com/owner/repo/commit/hash))

## [1.0.0] - 2026-12-18

### Added
- Initial release
```

## How to use

1. Open the repository in Claude Code
2. Type `/generate-changelog`
3. Review the generated `CHANGELOG.md`
4. Commit the file if satisfied

## Example

See `CHANGELOG.examples.md` for sample output generated from a real repository.

---

Built for the [Claude Builders Bounty](https://github.com/claude-builders-bounty/claude-builders-bounty) — $50 bounty.
