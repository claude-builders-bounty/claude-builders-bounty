# generate-changelog

Generate a structured `CHANGELOG.md` from a project's git history — categorizes
commits into **Added / Fixed / Changed / Removed**.

## Setup (3 steps)

1. Copy `changelog.sh` into your repo root.
2. Make it executable: `chmod +x changelog.sh`
3. Run it: `bash changelog.sh`

That's it. It writes `CHANGELOG.md` from the commits since your last git tag
(or the last 100 commits if there are no tags).

## Options

```bash
bash changelog.sh --since v1.2.0        # commits since a specific ref
bash changelog.sh --out HISTORY.md      # custom output file
bash changelog.sh --repo /path/to/repo  # run against another repo
```

## How categorization works

Commits are bucketed by their conventional-commit prefix (case-insensitive):

| Prefix | Bucket |
|--------|--------|
| `feat`, `feature`, `add`, `new` | **Added** |
| `fix`, `bug`, `hotfix`, `patch` | **Fixed** |
| `remove`, `delete`, `drop`, `rm` | **Removed** |
| everything else | **Changed** |

Merge commits are skipped.

## Example output

See `SAMPLE_CHANGELOG.md` in this folder (generated from a real repository).
