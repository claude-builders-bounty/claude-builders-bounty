# Changelog Generator

A bash script that generates a structured `CHANGELOG.md` from git history.

## Setup (3 steps)

1. Copy `changelog.sh` to your project root.
2. Make it executable: `chmod +x changelog.sh`
3. Run it: `bash changelog.sh`

## Usage

```bash
# Generate CHANGELOG.md (default)
bash changelog.sh

# Generate to a custom file
bash changelog.sh HISTORY.md
```

## How it works

- Fetches commits since the last git tag (or all commits if no tag exists).
- Auto-categorizes commits into `Added`, `Fixed`, `Changed`, `Removed`, and `Other` based on conventional commit prefixes.
- Outputs a properly formatted `CHANGELOG.md`.

## Conventional commit prefixes

| Prefix | Category |
|--------|----------|
| `feat:`, `feature:`, `add:` | Added |
| `fix:`, `bugfix:`, `bug:` | Fixed |
| `change:`, `refactor:`, `update:`, `chore:` | Changed |
| `remove:`, `delete:`, `drop:` | Removed |
| (anything else) | Other |

## Sample output

See `sample-output.md` for an example generated from a real repository.
