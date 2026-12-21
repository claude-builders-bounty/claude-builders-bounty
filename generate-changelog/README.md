# generate-changelog

Generate a structured `CHANGELOG.md` from git history — as a Claude Code
skill (`/generate-changelog`) or a plain script. Commits since the last tag
are grouped into **Added / Fixed / Changed / Removed** in
[Keep a Changelog](https://keepachangelog.com/) format.

## Setup (3 steps)

1. Copy `changelog.sh`, `generate_changelog.py` (and `SKILL.md` for Claude
   Code) into your project.
2. Preview the draft: `bash changelog.sh --dry-run`
3. Write it: `bash changelog.sh --update --version 1.2.0`

Requires only `git` and `python3` (standard library, no pip installs).

## Why it handles messy histories

- **No commit convention required.** Conventional Commits prefixes
  (`feat:`, `fix:`…) are used when present; free-form subjects fall back to
  verb heuristics (`Add…` → Added, `Fix…` → Fixed, `Remove…` → Removed).
- **Breaking changes** (`feat!:` or a `BREAKING CHANGE:` footer) are flagged
  inline.
- **Duplicate subjects** inside one release are collapsed.
- **Hand-written notes survive.** `--update` replaces only the
  `## [Unreleased]` section; released sections are kept verbatim.
- **No tags yet?** Falls back to the full history instead of failing.

## Options

| Flag | Effect |
|---|---|
| `--from <tag>` / `--to <ref>` | custom range (default: last tag..HEAD) |
| `--version X.Y.Z` | label the new section as a release |
| `--extra-categories` | split Documentation / Performance / Testing / Build / CI / Maintenance |
| `--include-merges` | keep merge commits |
| `--no-commit-links` | omit commit links |
| `--dry-run` | print only, write nothing |

## Sample

Generated from the real history of
[sxkhbn-ship-it/docpack](https://github.com/sxkhbn-ship-it/docpack)
(13 commits, tags `v0.1.0`–`v0.1.2`): see
[`sample/CHANGELOG.docpack.md`](sample/CHANGELOG.docpack.md).

## Tests

```bash
python3 -m pytest tests/ -q   # or: python3 tests/test_changelog.py
```
