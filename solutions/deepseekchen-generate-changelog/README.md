# generate-changelog

`git log` → Keep-a-Changelog, no dependencies (Python 3.8+, stdlib only).

## Setup (3 steps)

1. Copy this folder into `~/.claude/skills/generate-changelog/` (or
   `.claude/skills/` in the project — Claude Code picks up `SKILL.md`).
2. From your repo, run
   `bash <skill-dir>/changelog.sh --version 1.2.0 --update CHANGELOG.md`.
   The script locates its own `scripts/` directory, so it works from any
   directory — no need to `cd` into the skill.
3. Read the diff of `CHANGELOG.md` and correct any entry the parser mis-typed.

Without the skill, the script alone works from any directory:
`python3 <skill-dir>/scripts/generate_changelog.py --help` (use `python` on
Windows if `python3` is the Microsoft Store stub).

## What it does

| commit subject | section |
|---|---|
| `feat(auth): refresh tokens`, `add: retry` | Added |
| `fix: retry on 429`, `Fix crash on login` | Fixed |
| `remove: drop v1 endpoint`, `Remove the old API` | Removed |
| `deprecate: old flag`, `Deprecate the old flag` | Deprecated |
| `refactor: …`, `perf: …`, `deps: …`, `docs: …`, `chore: …`, `build: …`, `ci: …`, `test: …`, `Bump deps` | Changed |
| `feat!: drop v1 endpoint` or any `BREAKING CHANGE:` trailer | Breaking Changes |
| `Merge pull request …` | skipped |
| anything the parser cannot place | Other |

Conventional Commits always win. When a subject is not conventional, an
anchored leading-word heuristic is used (`Fix`/`hotfix`/`correct`, `Add`/`new`/
`implement`, `Remove`/`delete`/`drop`, `Deprecate`, `Change`/`refactor`/`update`/
`improve`/`perf`/`style`/`docs`/`build`/`ci`/`chore`/`test`/`deps`/`bump`, and
`Revert` → Removed). Words are matched at a word boundary, so `prefix the
output` is not a fix. The heuristic only reads the first word; it cannot know
intent, so review the Other section.

Merge commits (`^Merge\b`, case-insensitive) are skipped entirely, and entries
whose description is identical after dropping a trailing `(#123)`, case and
spacing collapse to the first one.

Default range is `<last tag>..HEAD`; pass `--since`, an explicit `RANGE`, or
`--all` to change it. `--since` and `--until` accept a tag/branch/sha or a
`YYYY-MM-DD` date — a revision becomes `<rev>..HEAD` instead of a broken
`--since=<rev>` date filter. `--until` works on its own (last tag..date, or
first commit..date when there is no tag). An unknown revision exits non-zero
with a clear message instead of producing an empty file. `--format json`
returns the same data structured; it refuses `--update` and exits 1.

Writing: a new `-o` file gets the standard `# Changelog` intro, an existing
changelog gets the new section merged (idempotent `--update`), an empty range
writes nothing and exits 0, `Unreleased` is never given a date, and output is
always LF-only (no CRLF on Windows).

## Sample output

Real output from `semantic-release/commit-analyzer` with
`--since v13.0.0 --version 14.0.0 --repo-url https://github.com/semantic-release/commit-analyzer`
(288 commits → 237 entries; the `# Changelog` intro is omitted here). Most
entries are dependency bumps — that is what this repo's history mostly is, and
the tool does not hide it:

```markdown
## [14.0.0] - 2026-12-07

### Changed
- **deps:** update dependency prettier to v3.10.1 (#987) ([38f77cf](https://github.com/semantic-release/commit-analyzer/commit/38f77cf))
- **deps:** update npm to v12.2.2 (#984) ([6e6af72](https://github.com/semantic-release/commit-analyzer/commit/6e6af72))
- **deps-dev:** bump brace-expansion from 1.1.16 to 1.1.21 (#971) ([26d6366](https://github.com/semantic-release/commit-analyzer/commit/26d6366))
… 232 more, nearly all `**deps:**` / `**action:**` bumps

### Removed
- Revert "chore(deps): update dependency ls-engines to v0.10.0" (#859) ([d439f65](https://github.com/semantic-release/commit-analyzer/commit/d439f65))

### Fixed
- **deps:** update dependency import-from-esm to v2 (#741) ([f106b76](https://github.com/semantic-release/commit-analyzer/commit/f106b76))
```

## Test

```bash
python -m unittest discover -s tests -p 'test_*.py'    # 62 tests
```

- 61 of the 62 run on this Windows box; `ShellEntryPointTest` skips because
  `bash` is not installed here (only git's `sh.exe` and `dash.exe`), and it
  invokes `bash <skill-dir>/changelog.sh --help` on hosts that do have bash.
  The wrapper was still exercised by hand on this box through git's `dash.exe`.
- `RealRepoTest` needs `git` on `PATH`; when git is missing those tests skip
  rather than fail. Run the suite with the portable git directory prepended:
  `$env:PATH = "C:\...\.tools\git\cmd;" + $env:PATH`.
- Everything else is offline: synthetic `git log` output plus `mock`.
