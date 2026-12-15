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

   `--stdout` prints the changelog without updating the destination, so you can
   review it first.

2. Read the output. It groups commits since the most recent git tag into
   **Added / Fixed / Changed / Removed** (plus a **Breaking changes** section
   when commits are marked breaking). The layout is inspired by
   [Keep a Changelog](https://keepachangelog.com).

3. Show the result to the user. If they approve it, write it to disk:

   ```bash
   bash "${CLAUDE_SKILL_DIR}/changelog.sh" --version 1.2.0
   ```

   Replace `1.2.0` with the requested version. Omit `--version` to use
   the default `Unreleased`.

## Updating an existing changelog

Check the target section before writing. The preview only shows the draft.
A merge requires an exact `# Changelog` line. New versions go after the
introduction, before the next `#` or `##` heading or final link definitions.

The script replaces **all notes in the matching section**, including
manual edits. It recognizes `## Unreleased`, `## [Unreleased]` and the same
forms for a supplied version. Any suffix starting with ` - ` is allowed.
The next `#` or `##` heading ends replacement. Only `##` headings can
be updated by version. The first `[label]: URL` definition in the last
section and everything after it are kept. Use headings at the left
margin with spaces or tabs before the title. Up to three leading spaces
are recognized. The script removes two or three leading spaces from
the heading following the draft so it stays outside the generated list.

The line parser ignores examples inside top-level code fences. It can
copy list fences and HTML blocks in untouched history after the update.
It refuses to parse through them to find a target or end a replacement.
This includes standalone HTML opening tags and lines starting with
`pre`, `iframe`, `div`, `details`, `textarea`, `script` or `style` tags.
It also checks structural tags such as `<section>Example` when the next
line is nonblank. It does not fully parse nested Markdown or HTML.

**Ambiguous merges exit with status 1 and leave the file intact.** Other
causes include headings that may belong to a list, multiline HTML comments,
possible multiline link labels, unclosed fences, possible Setext underlines,
a missing header or a duplicate match. Show the diagnostic
and offer the `--stdout` draft for manual integration. Use `--force` only
when the user explicitly wants to replace the entire file. Symlinks and
other non-regular targets are rejected. The script renames a temporary
file into place after generation succeeds. Custom Windows file ACLs can
be lost during replacement.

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
  `BREAKING CHANGE:` / `BREAKING-CHANGE:` footer line. Custom types such
  as `security(api)!:` also trigger the breaking section.
- Plain commit messages fall back to keyword matching (`add…` → Added,
  `fix…`/`prevent…`/`preserve…` → Fixed, `remove…`/`drop…` → Removed,
  anything else → Changed). The classifier is heuristic: see the README for
  its known limits.
- Merge commits are skipped by default.

## Previewing a draft

```bash
bash "${CLAUDE_SKILL_DIR}/changelog.sh" --stdout            # since the last tag
bash "${CLAUDE_SKILL_DIR}/changelog.sh" --stdout --from v1.0.0 --to HEAD
```

If the range is empty or all commits are filtered out, report that there
are no entries to add. The script leaves the destination untouched.
