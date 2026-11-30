# CHANGELOG Generator

A Python script that generates a structured `CHANGELOG.md` from a project's git history.

## Features

- Fetches commits since the last git tag (or all commits if no tags exist)
- Auto-categorizes commits into: **Added** / **Fixed** / **Changed** / **Removed**
- Outputs a properly formatted `CHANGELOG.md` following Keep a Changelog format
- Works with conventional commit messages and falls back to keyword detection
- Tested on real GitHub repos

## Installation

```bash
# Clone or copy the script
git clone https://github.com/your-username/claude-builders-bounty
cd claude-builders-bounty
```

## Usage

```bash
# Generate CHANGELOG.md from last tag (default)
python changelog.py

# Generate from a specific tag
python changelog.py --since v1.0.0

# Generate from all history (no tags)
python changelog.py --since ""

# Custom output file
python changelog.py --output CHANGELOG.md

# From a different repository
python changelog.py --repo /path/to/repo --output /path/to/CHANGELOG.md
```

## Requirements

- Python 3.7+
- Git repository

## Example Output

```markdown
# Changelog

## [v1.2.0] - 2026-11-30

### Added
- feat: add user authentication (a1b2c3d)
- feat: implement dark mode toggle (e4f5g6h)

### Fixed
- fix: resolve login redirect loop (i7j8k9l)

### Changed
- refactor: improve database query performance (m0n1o2p)
- docs: update API documentation (q3r4s5t)
```

## How It Works

1. Finds the most recent git tag (semver sorted)
2. Gets all commits since that tag using `git log`
3. Categorizes each commit:
   - **Added**: `feat:`, `feature:`, `add:`, `create:`, `implement:`, `introduce:`
   - **Fixed**: `fix:`, `bug:`, `patch:`, `repair:`, `resolve:`
   - **Removed**: `remove:`, `delete:`, `drop:`, `deprecate:`
   - **Changed**: everything else (refactor, docs, chore, style, perf, etc.)
4. Falls back to keyword matching in subject/body if no conventional prefix
5. Generates formatted CHANGELOG.md

## Testing

The script was tested on:
- A test repository with conventional commits
- The `psf/requests` repository (50 commits)

## License

MIT