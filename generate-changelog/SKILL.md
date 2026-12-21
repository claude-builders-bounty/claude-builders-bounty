---
name: generate-changelog
description: Generate or update a structured CHANGELOG.md from git history. Use when the user asks to write release notes, update the changelog, or summarize commits since the last tag/release.
---

# Generate Changelog

Build a Keep-a-Changelog style `CHANGELOG.md` from the project's git history,
grouped into **Added / Fixed / Changed / Removed**.

## Steps

1. Run the bundled generator from the repository root:

   ```bash
   bash changelog.sh --dry-run
   ```

   It collects commits since the last git tag (`git describe --tags --abbrev=0`),
   categorizes them (Conventional Commits prefixes first, verb heuristics for
   free-form messages), flags breaking changes, drops duplicate subjects, and
   links each entry to its commit when the remote is GitHub.

2. Review the draft with the user. Fix any miscategorized entries by editing
   the draft text — never rewrite commit history to make the output prettier.

3. Write it into `CHANGELOG.md`:

   ```bash
   bash changelog.sh --update                 # Unreleased section
   bash changelog.sh --update --version 1.2.0 # named release section
   ```

   `--update` replaces only the `## [Unreleased]` section and preserves every
   released section verbatim, so hand-written release notes are never lost.

## Options

- `--from <tag>` / `--to <ref>` — custom range (default: last tag..HEAD)
- `--extra-categories` — split Documentation / Performance / Testing / Build / CI / Maintenance out of Changed
- `--include-merges` — keep merge commits (skipped by default)
- `--no-commit-links` — plain entries without commit links

## Notes

- Works on repos with no tags (falls back to full history) and on repos that
  do not use Conventional Commits.
- Requires only `git` and `python3` (standard library).
