---
name: generate-changelog
description: Generate a structured, Keep-a-Changelog style CHANGELOG from git history. Use when the user asks for release notes, a changelog, "what changed since version X", or wants commit history grouped into Added/Fixed/Breaking Changes sections.
---

# Generate a CHANGELOG from git history

Turns git history into a reviewable changelog. Conventional Commits
(`feat(api): ...`, `fix!: ...`) are parsed first; non-conventional subjects
fall back to leading-word heuristics, and anything the parser cannot place is
kept verbatim under Other.

## When to use

- "write the changelog for this release"
- "what changed since v1.2.0?"
- "prepare release notes for the PR"
- the repo has a `CHANGELOG.md` that has fallen behind

## Steps

1. Generate the section for the new version. With no range given the script
   starts at the last tag automatically. `<skill-dir>` is wherever this folder
   was installed; the script resolves its own path, so run it from any
   directory:

```bash
bash <skill-dir>/changelog.sh --version 1.3.0 --repo-url https://github.com/OWNER/REPO
```

2. Merge it into the existing file instead of overwriting history (running
   this twice replaces the same section, it does not add a second one):

```bash
bash <skill-dir>/changelog.sh --version 1.3.0 --update CHANGELOG.md
```

3. Read the generated block and fix anything wrong *before* showing it to the
   user: entries land in Other when the subject is not conventional, feature
   commits can be mis-typed as `chore`, breaking changes can miss their
   migration note.

Pass an explicit range (`v1.2.0..HEAD`), `--since`, `--until`, or `--all`
(full history) when the last tag is not the boundary you want.

## Output contract

```markdown
## [1.3.0] - 2026-12-07

### Breaking Changes
- **api:** drop `v1` token endpoint (a1b2c3d)

### Added
- **auth:** refresh tokens (d4e5f6a)

### Other
- Document the retry policy (9f8e7d6)
```

A new `-o FILE` also gets the standard intro, so the result is a full
`CHANGELOG.md`:

```markdown
# Changelog

All notable changes to this project will be documented in this file.
```

## Rules

- Never invent entries: every line maps to a real commit sha.
- Merge commits (`^Merge\b`) are skipped; revert commits are kept (Removed).
- Duplicate descriptions are collapsed, ignoring a trailing `(#123)`, case and
  spacing.
- A `BREAKING CHANGE:` trailer promotes the commit into Breaking Changes even
  when the subject has no `!`.
- If the range is empty, write nothing, do not touch the output file, and exit
  0 — never emit a bare version heading.
- `Unreleased` is never given a date.
- Output is LF-only on every platform.

## Options

| flag | meaning |
|---|---|
| `RANGE` (positional) | explicit git range, e.g. `v1.2.0..HEAD` |
| `--since` | lower bound: tag/branch/sha, or a `YYYY-MM-DD` date |
| `--until` | upper bound: `YYYY-MM-DD` date; works alone and with `--since` |
| `--all` | full history instead of since the last tag |
| `--version` | heading label (default `Unreleased`) |
| `--repo-url` | link each sha to its commit page |
| `--format json` | machine-readable output (markdown only for `--update`) |
| `--update FILE` | merge into an existing changelog, idempotently |
| `-o FILE` | write elsewhere; a new file gets the `# Changelog` intro |
| `--today` | date stamped on releases (default: today) |

Exit code is non-zero when git fails or a `--since`/`--until` revision does not
exist, so CI can catch a bad range. Combining `--since` with a positional range
is a usage error, as is `--format json --update`.
