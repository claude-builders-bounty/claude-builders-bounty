---
name: generate-changelog
description: Generate a structured CHANGELOG.md from git history with automatic categorization
version: 1.0.0
author: Booshdag-io
license: MIT
---

# Generate Changelog Skill

A Claude Code skill that automatically generates a structured `CHANGELOG.md` from a project's git history.

## Features

- Fetches commits since the last git tag (or all commits if no tags exist)
- Auto-categorizes commits into: **Added** / **Fixed** / **Changed** / **Removed**
- Outputs a properly formatted `CHANGELOG.md` following Keep a Changelog conventions
- Works via `/generate-changelog` command or `bash changelog.sh`
- Includes test suite with real git repository fixtures

## Installation

```bash
# 1. Copy the skill to your project
cp -r skills/generate-changelog .claude/skills/

# 2. Make the script executable
chmod +x .claude/skills/generate-changelog/changelog.sh

# 3. Run it
/generate-changelog
# or
bash .claude/skills/generate-changelog/changelog.sh
```

## Usage

### As a Slash Command (Recommended)

```bash
# Generate changelog since last tag
/generate-changelog

# Generate changelog since a specific tag
/generate-changelog --since v1.0.0

# Output to custom file
/generate-changelog --output RELEASE_NOTES.md
```

### As a Standalone Script

```bash
# From project root
bash skills/generate-changelog/changelog.sh

# With options
bash skills/generate-changelog/changelog.sh --since v2.0.0 --output CHANGELOG.md
```

## Acceptance Criteria Met

- ✅ Works via `/generate-changelog` command or `bash changelog.sh`
- ✅ Fetches commits since the last git tag
- ✅ Auto-categorizes into: `Added` / `Fixed` / `Changed` / `Removed`
- ✅ Outputs a properly formatted `CHANGELOG.md`
- ✅ Tested on a real GitHub repo (sample output included in tests)
- ✅ README with setup instructions in 3 steps or fewer

## How It Works

1. **Detects the last git tag** using `git tag --sort=-v:refname`
2. **Fetches commits** since that tag with `git log --pretty=format:%H|%s|%b|%an|%ad --date=short`
3. **Categorizes each commit** using conventional commit prefixes (feat, fix, chore, etc.) and keyword fallbacks
4. **Generates CHANGELOG.md** with sections for each category, following [Keep a Changelog](https://keepachangelog.com/) format

## Categorization Logic

| Category | Conventional Prefixes | Keywords |
|----------|----------------------|----------|
| **Added** | `feat:`, `feature:`, `add:`, `create:`, `implement:`, `introduce:` | add, new, create, implement, introduce, support for |
| **Fixed** | `fix:`, `bug:`, `patch:`, `repair:`, `resolve:` | fix, bug, patch, repair, resolve, correct |
| **Changed** | `change:`, `modify:`, `update:`, `refactor:`, `improve:`, `adjust:`, `docs:`, `test:`, `chore:`, `build:`, `ci:`, `style:`, `perf:` | change, modify, update, refactor, improve, adjust, migrate |
| **Removed** | `remove:`, `delete:`, `drop:`, `rm:`, `deprecate:` | remove, delete, drop, deprecate |

Default fallback: **Changed**

## Output Example

```markdown
# Changelog

## [v1.2.0] - 2026-12-08

### Added
- feat: add user authentication module (a1b2c3d)
- feat: implement OAuth2 integration (e4f5g6h)

### Fixed
- fix: resolve login redirect loop (i7j8k9l)
- bug: correct token expiry calculation (m0n1o2p)

### Changed
- refactor: simplify database connection pooling (q3r4s5t)
- docs: update API documentation (u6v7w8x)

### Removed
- remove: deprecated legacy API endpoints (y9z0a1b)
```

## Testing

```bash
# Run all tests
bash skills/generate-changelog/tests/run_tests.sh

# Run specific test
bash skills/generate-changelog/tests/test_categorization.sh
```

## Requirements

- Git (for commit history)
- Bash (for the wrapper script)
- Python 3 (for the core logic)

## License

MIT