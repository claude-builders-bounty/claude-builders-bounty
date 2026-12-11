---
name: generate-changelog
description: Generate a structured CHANGELOG.md from git history, categorised into Added/Fixed/Changed/Removed.
---

# /generate-changelog

Generates a Keep-a-Changelog style `CHANGELOG.md` from the current repo's
git history.

## What it does

Runs `changelog.sh` (bundled alongside this skill) in the project root. The
script:

1. Finds the last git tag and collects every non-merge commit since then
   (or the whole history if there are no tags).
2. Categorises each commit into Added / Fixed / Changed / Removed using
   conventional-commit prefixes and keyword fallbacks.
3. Writes a formatted `CHANGELOG.md`.

## Usage

Invoke `/generate-changelog`. The skill runs:

```bash
bash "$(dirname "$0")/changelog.sh"
```

and reports how many commits were written and to which file.

## Options

The underlying script accepts:

- `-o OUT.md` — write to a specific file instead of `CHANGELOG.md`
- `--since TAG` — start from a specific tag/rev instead of the last tag
- `--stdout` — print to stdout instead of writing a file

## Requirements

- `git` on PATH
- `changelog.sh` present next to this `SKILL.md` (or on PATH)

## Bounty

claude-builders-bounty#1 ($50, powered by Opire).
