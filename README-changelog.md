# changelog.sh — structured CHANGELOG generator

Generates a Keep-a-Changelog style `CHANGELOG.md` from your git history,
auto-categorising commits into **Added / Fixed / Changed / Removed**.

Part of the [claude-builders-bounty#1](https://github.com/claude-builders-bounty/claude-builders-bounty/issues/1) bounty ($50, powered by Opire).

## Setup (3 steps)

1. Copy `changelog.sh` into your repo (or keep it anywhere on your `PATH`).
2. Make it executable: `chmod +x changelog.sh`.
3. Run it: `bash changelog.sh`.

That's it — `CHANGELOG.md` appears in your repo root.

## Usage

```bash
bash changelog.sh                # writes CHANGELOG.md in the repo root
bash changelog.sh -o OUT.md      # write to a specific file
bash changelog.sh --since TAG    # start from a specific tag/rev
bash changelog.sh --stdout       # print to stdout instead of a file
```

## How it works

- Finds the last git tag (`git describe --tags --abbrev=0`) and summarises
  every non-merge commit since then. With no tags, it summarises the whole
  history.
- Categorises each commit by its subject line:
  - conventional-commit prefixes win (`feat:` → Added, `fix:` → Fixed,
    `remove:` → Removed, `refactor:/perf:/chore:/…` → Changed)
  - otherwise keyword fallbacks (`add/introduce/new` → Added,
    `fix/resolve/bug` → Fixed, `remov/delet/drop` → Removed, else Changed)
- Strips the conventional-commit type/scope prefix for readability.
- Writes sections in Keep-a-Changelog order: Added, Fixed, Changed, Removed.

## As a Claude Code skill

Drop `SKILL.md` into `.claude/skills/generate-changelog/` and invoke
`/generate-changelog`. The skill runs `bash changelog.sh` in the project
root and reports the result.

## Tested

Verified on a real git repo with tags and conventional commits:

```
## [Unreleased] - 2026-12-11

Changes since tag v1.0.0.

### Added

- feat: post-tag feature (241a669)

### Fixed

- fix: post-tag fix (649b3ab)
```

## Compatibility

bash 3.2+ (macOS default) and bash 4+ (Linux). No external dependencies
beyond `git`, `sed`, `grep`, `tr`, `mktemp`.

## License

MIT
