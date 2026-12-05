---
name: generate-changelog
description: Generate a structured CHANGELOG.md from git history since the last tag.
---

# /generate-changelog

Generate a `CHANGELOG.md` grouped into Added / Fixed / Changed / Removed (and Other)
from the commits since the last git tag.

## Usage

```bash
bash changelog.sh [repo-dir] [output-file]
```

- `repo-dir` defaults to the current directory.
- `output-file` defaults to `CHANGELOG.md`.

## How it works

1. Finds the last git tag (`git describe --tags --abbrev=0`).
2. Reads commit subjects since that tag (or all history if there is no tag).
3. Categorizes each commit by its conventional-commit prefix or keywords.
4. Writes a formatted `CHANGELOG.md`.

## Categories

- **Added**: `feat`, `add`, `new`
- **Fixed**: `fix`, `bug`
- **Removed**: `remove`, `delete`, `drop`
- **Changed**: `refactor`, `change`, `update`, `improve`
- **Other**: everything else

## Setup (3 steps)

1. Copy `changelog.sh` into your project (or keep it in this skill folder).
2. `chmod +x changelog.sh`
3. Run `bash changelog.sh` — it writes `CHANGELOG.md` in the repo root.

## Testing

Run `bash test_changelog.sh` (uses a temporary git repo with a tag).
See `sample-output.md` for an example generated changelog.