---
name: generate-changelog
description: Generate a structured CHANGELOG.md from a project's git history,
  categorized into Added / Changed / Fixed / Removed. Use when the user asks to
  create, update, or regenerate a changelog or release notes from commits.
---

# Generate Changelog

Produce a Keep-a-Changelog formatted `CHANGELOG.md` from the repository's git
history, automatically grouping commits into **Added**, **Changed**, **Fixed**,
and **Removed**.

## When to use

Use this skill whenever the user says things like:
- "generate a changelog"
- "update the changelog"
- "write release notes from recent commits"
- "what changed since the last release"

## Instructions

1. Confirm you are in the target git repository. If not, ask which directory to
   run in.
2. Decide the starting point:
   - Default: the most recent git tag (commits after it).
   - If the user names a version or date, use that as the starting point.
   - If the repo has no tags, use the full history.
3. Run the generator:

   ```bash
   bash changelog.sh
   ```

   Or with options:

   ```bash
   bash changelog.sh -o CHANGELOG.md      # choose the output file
   bash changelog.sh --since v1.2.0       # start from a specific tag
   bash changelog.sh --stdout             # preview without writing
   ```

4. Review the generated `CHANGELOG.md`. If a commit was miscategorized, adjust
   by editing its commit message prefix (`feat:`, `fix:`, etc.) and re-run, or
   hand-edit the entry.

## Categorization rules

Commits are grouped by their message prefix (Conventional Commits style):

| Prefix / keyword            | Category |
| --------------------------- | -------- |
| `feat:`, `add:`, `new:`     | Added    |
| `fix:`, `bugfix:`, `hotfix:`| Fixed    |
| `refactor:`, `perf:`, `docs:`, `chore:`, `style:`, `test:`, `build:`, `ci:` | Changed |
| `remove:`, `delete:`, `drop:`, `deprecate:` | Removed |
| A `!` after the type, or "breaking" in the message | Changed + `[BREAKING]` |

If a commit has no recognizable prefix, keywords in the message are sniffed
(`add`/`new`/`introduce`/`support` → Added, `fix`/`repair`/`resolve`/`patch` →
Fixed, `remove`/`delete`/`drop`/`retire` → Removed, otherwise Changed).

## Output format

The script follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/):

```markdown
# Changelog

## [Unreleased] - 2026-12-13

_Changes since v1.0.0._

### Added
- feat: dark mode toggle (a1b2c3d)

### Fixed
- fix: crash on empty input (e4f5g6h)
```

Each entry keeps the commit subject and its short hash so changes are traceable.
