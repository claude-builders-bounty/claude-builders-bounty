# generate-changelog

A Claude Code skill **plus a standalone bash script** that generates a
structured `CHANGELOG.md` from git history — Keep a Changelog format,
Conventional Commits aware, idempotent, zero dependencies (bash 3.2+ and git).

## Setup (3 steps)

1. **Install** — copy this folder into your project (or your skills dir):

   ```bash
   cp -r generate-changelog .claude/skills/
   ```

2. **Run** — from any git repository:

   ```bash
   bash .claude/skills/generate-changelog/changelog.sh
   # or, inside Claude Code:  /generate-changelog
   ```

3. **Commit** the generated `CHANGELOG.md`.

## What it does

- Collects non-merge commits since the last git tag
  (`git describe --tags --abbrev=0`; full history when there is no tag;
  `--since <ref>` to override)
- Categorizes them into **Added / Fixed / Changed / Removed** —
  Conventional Commits types first, keyword fallback second,
  `⚠️ BREAKING:` flag for breaking changes
- Inserts the new section at the top of an existing `CHANGELOG.md`
  (preamble and old sections untouched), or creates the file with the
  standard Keep a Changelog header
- Re-running the same release is a **no-op** (`--force` to rewrite)

## Options

| Flag | Meaning |
|---|---|
| `--since <ref>` | commits since `<ref>` (default: last tag, or all) |
| `--version <ver>` | version label for the section (default: `Unreleased`, or `0.1.0`) |
| `--output <file>` | target file (default: `CHANGELOG.md`) |
| `--dry-run` | print the section to stdout instead of writing |
| `--force` | rewrite an existing section for the same version |

## Files

```
generate-changelog/
├── SKILL.md                      # the Claude Code skill (/generate-changelog)
├── changelog.sh                  # the engine (also works standalone)
├── test.sh                       # 19-check test suite
├── README.md                     # this file
└── examples/
    └── sample-CHANGELOG.md       # sample output from the test repo
```

## Tests

```bash
bash test.sh
```

Builds a scratch repo with known commits — conventional and non-conventional
messages, `!` and body breaking markers, a merge commit — and asserts every
commit lands in the right section, sections stay ordered, `--since` works,
re-runs are no-ops, no-tag repos default to `0.1.0`, existing changelogs keep
their preamble and old sections, and empty ranges are a clean no-op.

## License

MIT — same as the bounty it was built for.