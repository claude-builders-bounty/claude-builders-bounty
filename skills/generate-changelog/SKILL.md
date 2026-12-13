---
name: generate-changelog
description: Generate a structured CHANGELOG section from git history. Use when the user asks for a changelog, release notes, "what changed since the last release", or runs /generate-changelog.
---

# generate-changelog

Build a `CHANGELOG.md` section from commits since the last tag.

## Run it

```bash
bash changelog.sh                       # print the section
bash changelog.sh --write                # prepend it to CHANGELOG.md
bash changelog.sh --since v1.2.0         # explicit base
bash changelog.sh --version 1.3.0        # heading (default: Unreleased)
```

## How commits are categorised

| Prefix (or keyword) | Section |
|---|---|
| `feat`, `add`, `new` | Added |
| `fix`, `hotfix`, `bug` | Fixed |
| `remove`, `drop`, `delete` | Removed |
| `refactor`, `perf`, `docs`, `chore`, `ci`, `style`, `test`, anything else | Changed |

A `!` after the type (`feat(api)!:`) or `BREAKING CHANGE` in the body moves the
entry into **⚠️ Breaking changes** instead of its category. That section exists
because a reader skimming release notes can survive a missing "Added" line, but
not an unnoticed break.

## What to tell the user afterwards

1. Which tag the section covers (or that no tag was found and full history was used).
2. Counts per section, so they can sanity-check the split.
3. If **Breaking changes** is non-empty, say so first and quote those lines.

## Limits

Prefix-based classification is a heuristic: a repo that writes
`"Update stuff"` for a feature will land in Changed. Do not relabel commits
silently; if the split looks wrong, say the history does not follow a convention
rather than inventing categories.
