# generate-changelog — CHANGELOG from git history

A Claude Code skill (plus a standalone bash script) that generates a
structured `CHANGELOG.md` from your git history: it collects the commits
since the last git tag and auto-categorizes them into
**Added / Fixed / Changed / Removed** in
[Keep a Changelog](https://keepachangelog.com/) format.

## Setup (3 steps)

1. Copy the `generate-changelog/` folder into your Claude Code skills
   directory: `cp -r generate-changelog ~/.claude/skills/`
2. `cd` into any git project.
3. In Claude Code, run `/generate-changelog` — or from a terminal:
   `bash ~/.claude/skills/generate-changelog/changelog.sh --version 1.2.0`

## Usage

```bash
bash changelog.sh [--repo DIR] [--since REF] [--version X.Y.Z]
                  [--output FILE] [--date YYYY-MM-DD]
```

| Option          | Meaning                                             | Default            |
|-----------------|-----------------------------------------------------|--------------------|
| `--repo DIR`    | Repository to read                                  | current directory  |
| `--since REF`   | Start ref instead of the last tag                   | last git tag       |
| `--version V`   | Version heading for the new section                 | `Unreleased`       |
| `--output FILE` | Changelog path                                      | `CHANGELOG.md`     |
| `--date DATE`   | Release date (`YYYY-MM-DD`)                         | today              |

Categorization follows Conventional Commits (`feat` → Added,
`fix` → Fixed, remove/delete/drop → Removed, everything else → Changed),
with keyword fallbacks for free-form subjects. Breaking changes
(`feat!:` or a `BREAKING CHANGE` footer) are flagged with `⚠️ BREAKING`.
The new section is inserted at the top of an existing `CHANGELOG.md`;
the file is created with a standard header when missing.

## Sample output

Generated from a sample repository (see `examples/sample-CHANGELOG.md`
for the full file):

```markdown
## [0.2.0] - 2026-11-29

### Added

- Add OAuth login (auth) (9ff9982)
- Export reports to CSV (dfa777a)
- Change config file format ⚠️ BREAKING (b000525)

### Changed

- Update README install steps (0f2aad4)
- Simplify config loader (857d07f)
- Speed up search indexing (b24557c)

### Fixed

- Prevent crash on empty cart (4846a3e)
- Handle timeout retries (api) (dd58d83)

### Removed

- Drop legacy XML importer (7b4ad47)
```

## Tests

`bash tests/run-test.sh` builds a throwaway git repo with
feat/fix/docs/refactor/perf/remove commits, runs the script, and asserts
every commit lands in the right section.

## License

MIT
