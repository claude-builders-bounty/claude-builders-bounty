# Skill: Generate Structured CHANGELOG from Git History

> Automatically generates a `CHANGELOG.md` from git commits since the last tag.
> Works via `/generate-changelog` or `bash skills/generate-changelog/changelog.sh`.

## How It Works

1. Finds the most recent git tag (or uses the first commit if no tags exist)
2. Fetches all commits since that tag
3. Classifies each commit into a category using conventional-commit prefixes and heuristics
4. Outputs a sorted, formatted `CHANGELOG.md`

## Usage

### Option A: Bash Script (recommended for CI/CD)

```bash
bash skills/generate-changelog/changelog.sh
```

### Option B: With Custom Range

```bash
# Since a specific tag
bash skills/generate-changelog/changelog.sh --since v1.2.0

# From date to date
bash skills/generate-changelog/changelog.sh --since 2025-01-01 --until 2025-06-01

# Output to stdout instead of file
bash skills/generate-changelog/changelog.sh --stdout
```

### Option C: As a Claude Code Skill

Tell Claude Code: `/generate-changelog` and it will read this SKILL.md and execute the script.

## Categories

| Prefix | Category | Examples |
|--------|----------|---------|
| `feat`, `feature` | **Added** | New features, capabilities |
| `fix`, `bugfix` | **Fixed** | Bug fixes |
| `refactor`, `refactored` | **Changed** | Refactors, restructures (no behavior change) |
| `perf`, `performance` | **Changed** | Performance improvements |
| `docs`, `doc` | **Changed** | Documentation updates |
| `style`, `formatting` | **Changed** | Code style, formatting (no logic change) |
| `test`, `testing` | **Fixed** | Test additions, fixes |
| `chore`, `build`, `ci` | **Changed** | Build, CI, dependency changes |
| `remove`, `delete` | **Removed** | Removed features, files |
| `break`, `breaking` | **Removed** | Breaking changes |
| `security`, `sec` | **Fixed** | Security fixes |
| Other / unknown | **Changed** | Default fallback |

## Output Format

The generated `CHANGELOG.md` follows [Keep a Changelog](https://keepachangelog.com/) format:

```markdown
# Changelog

All notable changes to this project will be documented in this file.

## [Unreleased]

### Added
- New user authentication flow via OAuth2 (#123)

### Fixed
- Memory leak in background worker (#124)

### Changed
- Migrated from webpack to vite for faster builds (#125)

### Removed
- Deprecated legacy API endpoint (/api/v1/legacy) (#126)

---

## [1.2.0] - 2025-06-15

### Added
- ...
```

## The Script

See [`changelog.sh`](./changelog.sh) for the full implementation.

## Setup (3 steps)

1. Copy this entire `skills/generate-changelog/` directory into your project's `skills/` folder
2. Make the script executable: `chmod +x skills/generate-changelog/changelog.sh`
3. Run: `bash skills/generate-changelog/changelog.sh`

That's it. No dependencies beyond `git` and standard Unix tools (`awk`, `sed`, `sort`).

## Sample Output (from this repo)

Run on the `claude-builders-bounty` repo:

```bash
$ bash skills/generate-changelog/changelog.sh --stdout
# Changelog
## [Unreleased]
### Added
- CLAUDE.md template for Next.js + SQLite SaaS projects (#5345)
- Initial repo structure with README and LICENSE (#1)
```

## Tips

- **Tag your releases**: The script uses git tags to determine the "since" point. Always tag before running.
- **Conventional commits work best**: If your team uses `feat:`, `fix:`, etc. prefixes, categorization will be more accurate.
- **CI/CD integration**: Add `bash skills/generate-changelog/changelog.sh` to your release workflow to auto-generate changelogs.
- **Manual edits are fine**: The generated output is a starting point. Edit before releasing.
