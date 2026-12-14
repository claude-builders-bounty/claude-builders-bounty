---
name: generate-changelog
description: Generate a structured CHANGELOG.md from git history since the last tag. Use when the user asks to create, update, or generate a changelog, or types /generate-changelog.
---

# Generate Changelog

Generate a structured `CHANGELOG.md` from the repository's git history using
the bundled script `changelog.sh` (same directory as this file).

## Installation

Claude Code discovers project skills in `.claude/skills/`. Install this skill
with:

```bash
mkdir -p .claude/skills
cp -r /path/to/skills/generate-changelog .claude/skills/
```

Then `/generate-changelog` is available in that project.

## When to use

- The user says "generate a changelog", "update the CHANGELOG", or runs
  `/generate-changelog`.
- Before cutting a release, to draft the release notes from merged commits.

## What to do

1. From the repository root, run (note the quoted variable — paths may
   contain spaces):

   ```bash
   bash "${CLAUDE_SKILL_DIR}/changelog.sh" --stdout
   ```

   `--stdout` prints the changelog without writing any file, so you can
   review it first.

2. Read the output. It groups commits since the most recent git tag into
   **Added / Fixed / Changed / Removed** (plus a **Breaking changes** section
   when commits are marked breaking), following the
   [Keep a Changelog](https://keepachangelog.com) format.

3. Show the result to the user. If they approve it, write it to disk:

   ```bash
   bash "${CLAUDE_SKILL_DIR}/changelog.sh" --version <X.Y.Z>
   ```

   Ask the user for the version label; if they don't give one, keep the
   default `Unreleased`.

## Existing changelogs are preserved

When `CHANGELOG.md` already exists, the script never destroys it: the section
for `--version` is replaced (older releases are kept) and the new section is
inserted under the `# Changelog` header. The write is atomic (temp file +
rename). If the target file exists but does not look like a changelog (no
`# Changelog` header), the script refuses to write — pass `--force` to
overwrite anyway. Never suggest `--force` unless the user explicitly wants
the old file replaced.

## Options worth knowing

| Flag | Effect |
|------|--------|
| `--from <ref>` | Start counting after this ref (default: most recent tag reachable from `--to`; full history if the repo has no tags) |
| `--to <ref>` | Stop at this ref (default: `HEAD`). If `--to` names a tag, the range ends at that tag and the base is the previous tag |
| `--first-parent` | Follow only the first parent (tag discovery + history) |
| `--version <name>` | Version label in the header (default: `Unreleased`) |
| `-o, --output <file>` | Write to a custom path instead of `./CHANGELOG.md` |
| `--stdout` | Print instead of writing |
| `--force` | Overwrite the output file instead of merging |
| `--include-merges` | Also list merge commits (always under "Changed") |
| `--include-chore` | Also list chore/ci/build/test/style commits under "Other" |

## Conventions the script understands

- Conventional Commits: `feat:`, `fix:`, `perf:`, `refactor:`, `remove:`,
  with optional scope `feat(api):` and breaking marker `feat(api)!:` or a
  `BREAKING CHANGE:` / `BREAKING-CHANGE:` footer line.
- Plain commit messages fall back to keyword matching (`add…` → Added,
  `fix…`/`prevent…`/`preserve…` → Fixed, `remove…`/`drop…` → Removed,
  anything else → Changed). The classifier is heuristic: see the README for
  its known limits.
- Merge commits are skipped by default.

## Dry-run flow (no files written)

```bash
bash "${CLAUDE_SKILL_DIR}/changelog.sh" --stdout            # since the last tag
bash "${CLAUDE_SKILL_DIR}/changelog.sh" --stdout --from v1.0.0 --to HEAD
```

If the script reports "no commits in range", tell the user there is nothing
new since the last tag instead of writing an empty changelog.