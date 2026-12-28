---
name: generate-changelog
description: Generate a structured CHANGELOG section from git history, grouped by Conventional Commits type. Use when the user asks for a changelog, release notes, or "what changed since <tag>".
---

# /generate-changelog

Generate a Keep a Changelog-style section from the repository's git history
using the bundled `scripts/changelog.sh` (pure bash + git, no dependencies).

## Usage

```bash
# Unreleased section since the latest tag
./scripts/changelog.sh

# A named release between two refs
./scripts/changelog.sh --from v1.2.0 --to v1.3.0 --version 1.3.0

# Write to a file instead of stdout
./scripts/changelog.sh --version 1.3.0 --output RELEASE_NOTES.md
```

| Flag | Default | Meaning |
| --- | --- | --- |
| `--from <ref>` | latest tag reachable from `--to`, else root commit | start of range (exclusive) |
| `--to <ref>` | `HEAD` | end of range (inclusive) |
| `--version <name>` | `Unreleased` | heading label |
| `--output <file>` | stdout | write result to a file |
| `--repo-url <url>` | derived from `origin` | base URL for commit links |

## How it works

1. Reads non-merge commits in `<from>..<to>`, oldest first.
2. Parses Conventional Commits subjects: `type(scope)!: title`.
3. Groups entries under **Breaking Changes** (`!` or `BREAKING CHANGE:` footer),
   **Added** (`feat`), **Fixed** (`fix`), **Changed** (`refactor`/`perf`/`style`),
   **Documentation** (`docs`), **Tests** (`test`), **Build & CI**
   (`build`/`ci`/`chore`), and **Other** (anything unrecognized).
4. Prefixes scoped entries with `**scope:**` and appends a linked short hash.
5. Dates the section with the `--to` commit's date, so output is reproducible.

## Instructions for Claude

- Run the script; do not hand-write entries from `git log` output.
- If the user names a version, pass `--version`; if they name a range, pass
  `--from`/`--to`. Otherwise use the defaults and say which range was used.
- Show the generated markdown to the user before writing it anywhere. Only
  prepend it to `CHANGELOG.md` (creating it with a `# Changelog` header if
  missing) after the user confirms, or if they explicitly asked you to update
  the file.
- Never invent entries for commits that do not exist, and never drop Breaking
  Changes entries when summarizing.
- If the range is empty, report that instead of writing an empty section.

## Example output

See [`example-CHANGELOG.md`](./example-CHANGELOG.md) in this folder.
