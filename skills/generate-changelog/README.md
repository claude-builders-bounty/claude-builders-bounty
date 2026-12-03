# generate-changelog

A zero-dependency bash script + Claude Code skill that builds a structured
`CHANGELOG.md` from git history, grouped into **Added / Fixed / Changed / Removed**.

## Setup (3 steps)

1. Copy `skills/generate-changelog/` into your repo (or clone this repo and run
   the script from any git repository root).
2. Make sure your repo has git tags for releases (`git tag v1.0.0`). Untagged
   repos work too — the script uses full history.
3. Run `bash changelog.sh` — or invoke the skill with `/generate-changelog`.

## Usage

```bash
bash changelog.sh                  # last tag..HEAD → CHANGELOG.md
bash changelog.sh --dry-run        # preview without writing
bash changelog.sh --since v0.9.0   # custom range
bash changelog.sh --version 1.2.0  # header "## [1.2.0] - <date>"
bash changelog.sh --prepend        # keep existing changelog, add entry on top
```

## Test

```bash
bash test_changelog.sh   # builds a temp repo, asserts all 4 categories appear
```

See `SAMPLE_CHANGELOG.md` for real output generated from `pallets/markupsafe`
(22 commits since tag `3.0.4`, filtered to 8 non-merge commits).
