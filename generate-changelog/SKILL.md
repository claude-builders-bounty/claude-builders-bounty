---
name: generate-changelog
description: Generate or update a structured CHANGELOG.md from git history. Use when asked for a changelog, release notes, or "what changed since the last tag", or when /generate-changelog is invoked. Conventional Commits aware, Keep a Changelog format, idempotent re-runs.
---

# Generate Changelog

Turn git history into a Keep a Changelog–style `CHANGELOG.md`: non-merge
commits since the last tag, auto-categorized into Added / Fixed / Changed /
Removed, inserted at the top of the file without touching anything else.

## Quick start

```bash
bash changelog.sh            # commits since the last tag → CHANGELOG.md
```

Inside Claude Code this skill is also available as `/generate-changelog`.

## Which mode to use

| Situation | Command |
|---|---|
| Normal release | `bash changelog.sh` |
| Explicit version label | `bash changelog.sh --version 1.2.0` |
| Custom range | `bash changelog.sh --since v1.1.0` |
| Preview before writing | `bash changelog.sh --dry-run` |
| Rewrite an existing section | `bash changelog.sh --force` |
| Different target file | `bash changelog.sh --output docs/CHANGES.md` |

## How categorization works

1. **Conventional Commits map precisely.**
   `feat:` → Added · `fix:` → Fixed ·
   `refactor:` / `perf:` / `style:` / `build:` / `ci:` / `test:` / `docs:` /
   `chore:` / `revert:` → Changed.
2. **Keyword fallback** for everything else (checked on the subject line):
   add / create / introduce / new / support → Added ·
   fix / resolve / close / patch / correct / repair → Fixed ·
   remove / delete / drop / retire → Removed ·
   anything else → Changed.
3. **Breaking changes** — a `!` after the type (`feat!:`, `fix(api)!:`) or a
   `BREAKING CHANGE:` line in the commit body — get a `⚠️ BREAKING:` prefix
   and stay in their type's section.

Merge commits are skipped. Re-running the same version is a no-op unless
`--force` is passed, so it is safe to run on every commit.

## Notes for the agent

- Run the script; do not hand-write the changelog. It is deterministic and
  tested (`bash test.sh`, 19 checks).
- After generating, skim the output and sanity-check surprising placements
  (e.g. a `chore:` that was really a feature) — fix the commit message or
  accept the fallback, not the file.
- The version label defaults to `Unreleased` when a tag exists and `0.1.0`
  otherwise; pass `--version` for dated releases.
- The script inserts the new section above existing ones and preserves the
  Keep a Changelog preamble; an existing `CHANGELOG.md` is never reordered.
- Exit codes: `0` ok (including no-op) · `1` not a repo / no commits ·
  `2` bad usage.