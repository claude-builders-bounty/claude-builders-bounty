# Generate Changelog

Claude Code skill that generates a structured `CHANGELOG.md` from git history.

## Setup (3 steps)

1. Copy `generate_changelog.py` and `changelog.sh` somewhere on your `PATH`.
2. Make them executable: `chmod +x changelog.sh generate_changelog.py`.
3. Run `./changelog.sh` inside any git repo.

## Usage

```bash
./changelog.sh                  # writes CHANGELOG.md (since last tag)
./changelog.sh -o OUT.md       # custom output path
./changelog.sh --tag v1.0.0    # diff from a specific tag
```

## Output

Commits are grouped into `Added`, `Fixed`, `Changed`, `Removed` based on
conventional-commit prefixes (`feat`, `fix`, `chore`, `remove`, ...) or
leading verbs.
PY