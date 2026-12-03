---
name: generate-changelog
description: Generate a structured Keep a Changelog CHANGELOG.md from git history. Use when asked to create, update, or draft a changelog, release notes, or a history of changes from commits.
---

# Generate a structured CHANGELOG from git history

Produce a `CHANGELOG.md` in **Keep a Changelog** format (keepachangelog.com) from the repository's git history. No external packages are needed; `scripts/changelog.py` is standard-library only.

## When to use

The user asks to "generate a changelog", "update CHANGELOG", "write release notes", or "summarize git history into a changelog".

## Steps

1. **Read history.** From the repo root, prefer conventional commits. If tags exist, group per release; otherwise emit a single `## [Unreleased]` section. Use `scripts/changelog.py`, do not hand-write entries.
2. **Categorize** each commit into Keep a Changelog sections:
   - `feat`, `add` -> **Added**
   - `fix`, `bugfix` -> **Fixed**
   - `refactor`, `perf`, `change`, `chore`, `docs`, `style`, `test`, `build`, `ci` -> **Changed**
   - `remove`, `revert`, `delete` -> **Removed**
   - breaking change marker (`!` or `BREAKING CHANGE:` in body) -> also note under **Changed** with a "BREAKING" prefix
   - anything unconventional -> **Changed**
   Security fixes (`security`, CVE, vulnerability) -> **Security**; deprecations (`deprecate`) -> **Deprecated**.
3. **Write `CHANGELOG.md`** at repo root. Keep an existing preamble (`# Changelog`, format note, links) if present. Newest release first; `Unreleased` at top when not tagging.
4. **Validate.** Run `python3 scripts/changelog.py --check` (or the repo's tests) to confirm no empty sections and valid ordering; run any repo markdown linter.

## CLI

```bash
python3 scripts/changelog.py [REPO] [--since TAG] [--out CHANGELOG.md] [--title Changelog]
```

- `REPO` defaults to the current directory (must be a git repo).
- `--since` limits history to commits after a ref/tag.
- `--check` validates an existing file instead of writing.
- Reads `git log`; writes nothing except the output file. It never commits or pushes.

## Output shape

```markdown
# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- ...

### Changed
- ...

### Fixed
- ...
```

## Notes

- Commits are not invented; every line maps to a real commit subject and short SHA.
- Merge commits are skipped.
- Subjects are stripped of the conventional-commit prefix in the rendered text.
- If there are no matching commits, emit an empty `## [Unreleased]` with no sections rather than fabricating entries.
