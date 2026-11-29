---
name: generate-changelog
description: Generate or update a structured CHANGELOG.md from git history since the last tag, auto-categorizing commits into Added / Fixed / Changed / Removed (Keep a Changelog format). Use when the user asks to generate a changelog, draft release notes, summarize changes since the last release, or runs /generate-changelog.
---

# Generate CHANGELOG from git history

Creates or updates `CHANGELOG.md` in the current git repository from all
non-merge commits since the last git tag.

## How to run

Run the bundled script from this skill's directory, pointed at the target
repository (defaults to the current working directory):

```bash
bash changelog.sh [--repo DIR] [--since REF] [--version X.Y.Z]
                  [--output FILE] [--date YYYY-MM-DD]
```

- `--version X.Y.Z` — heading for the new section. Omit for `## [Unreleased]`.
- `--since REF` — start from a specific tag/commit instead of the last tag.
- The script prints the generated section to stdout and inserts it at the
  top of `CHANGELOG.md` (creating the file with a standard
  Keep-a-Changelog header when it doesn't exist yet).
- If there are no commits since the last tag, it reports that and leaves
  the file unchanged.

After running it, show the user the generated section and the path of the
updated file. If the script errors because the directory is not a git
repository, say so plainly and stop.

## Categorization rules

Commits are grouped using Conventional Commits types, with keyword
fallbacks for free-form subjects:

| Category  | Commit types / keywords                                        |
|-----------|----------------------------------------------------------------|
| Added     | `feat`, subjects starting with "add …"                          |
| Fixed     | `fix`, `bugfix`, `hotfix`, subjects starting with "fix …"       |
| Removed   | `remove`/`delete` types, subjects containing "remove/delete/drop …" |
| Changed   | everything else (`refactor`, `perf`, `docs`, `chore`, `style`, `test`, `revert`, …) |

Commits marked breaking (`feat!:` or a `BREAKING CHANGE` footer) get a
`⚠️ BREAKING` suffix. Merge commits and release-bump commits are skipped.
Entries keep the commit's scope and short hash, e.g.
`- Add OAuth login (auth) (a1b2c3d)`.
