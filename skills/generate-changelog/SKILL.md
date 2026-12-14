---
name: generate-changelog
description: Generate a structured CHANGELOG.md from git history since the last tag. Use when the user asks to create, update, or generate a changelog, or types /generate-changelog.
---

# Generate Changelog

Generate a structured `CHANGELOG.md` from the repository's git history using
the bundled script `changelog.sh` (same directory as this file).

## When to use

- The user says "generate a changelog", "update the CHANGELOG", or runs
  `/generate-changelog`.
- Before cutting a release, to draft the release notes from merged commits.

## What to do

1. From the repository root, run:

   ```bash
   bash <skill-dir>/changelog.sh --stdout
   ```

   Replace `<skill-dir>` with the directory containing this `SKILL.md`.
   `--stdout` prints the changelog without writing any file, so you can
   review it first.

2. Read the output. It groups commits since the most recent git tag into
   **Added / Fixed / Changed / Removed** (plus a **Breaking changes** section
   when commits are marked breaking), following the
   [Keep a Changelog](https://keepachangelog.com) style.

3. Show the result to the user. If they approve it, write it to disk:

   ```bash
   bash <skill-dir>/changelog.sh --version <X.Y.Z>
   ```

   This writes `CHANGELOG.md` in the repository root. Ask the user for the
   version label; if they don't give one, keep the default `Unreleased`.

## Options worth knowing

| Flag | Effect |
|------|--------|
| `--from <ref>` | Start counting after this ref (default: most recent tag; full history if the repo has no tags) |
| `--to <ref>` | Stop at this ref (default: `HEAD`) |
| `--version <name>` | Version label in the header (default: `Unreleased`) |
| `-o, --output <file>` | Write to a custom path instead of `./CHANGELOG.md` |
| `--stdout` | Print instead of writing |
| `--include-merges` | Also list merge commits |
| `--include-chore` | Also list chore/ci/build/test/style commits under "Other" |

## Conventions the script understands

- Conventional Commits: `feat:`, `fix:`, `perf:`, `refactor:`, `remove:`,
  with optional scope `feat(api):` and breaking marker `feat(api)!:` or a
  `BREAKING CHANGE:` footer.
- Plain commit messages fall back to keyword matching (`add…` → Added,
  `fix…` → Fixed, `remove…`/`drop…` → Removed, anything else → Changed).
- Merge commits are skipped by default.

## Dry-run flow (no files written)

```bash
bash <skill-dir>/changelog.sh --stdout            # since the last tag
bash <skill-dir>/changelog.sh --stdout --from v1.0.0 --to HEAD
```

If the script reports "no commits in range", tell the user there is nothing
new since the last tag instead of writing an empty changelog.
