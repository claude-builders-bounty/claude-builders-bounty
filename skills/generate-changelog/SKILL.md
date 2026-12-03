---
name: generate-changelog
description: Generate or update a structured CHANGELOG.md from git history. Use when the user asks for a changelog, release notes, or `/generate-changelog`.
---

# Generate Changelog

Produce a Keep-a-Changelog-style `CHANGELOG.md` from the repository's git history.

## Steps

1. Run the bundled script from the repo root:

   ```bash
   bash skills/generate-changelog/changelog.sh --dry-run   # preview first
   bash skills/generate-changelog/changelog.sh            # write CHANGELOG.md
   ```

   Useful flags: `--since <tag>` (custom range), `--version X.Y.Z` (release header),
   `--prepend` (insert new entry above existing changelog), `--output FILE`.

2. Review the generated entry. If the repo already has a `CHANGELOG.md`, prefer
   `--prepend` so prior releases are preserved.

3. Report back the range used (last tag → HEAD, or all commits if untagged),
   the commit count, and the file written.

## Behavior notes

- Commits are grouped into `Added` / `Fixed` / `Changed` / `Removed` using
  Conventional Commit prefixes (`feat`, `fix`, `refactor`/`chore`/`docs`,
  `remove`/`breaking`) with keyword fallback for non-conventional messages.
- Merge commits are excluded. Duplicate subjects are listed once.
- Untagged repos fall back to full history under an `## Unreleased` heading.
