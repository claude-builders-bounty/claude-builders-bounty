# changelog.sh

Generate a structured `CHANGELOG.md` from your git history. Zero dependencies, pure bash.

## Features

- **Conventional Commits** — Parses `feat:`, `fix:`, `refactor:`, etc. automatically
- **Scopes** — Preserves `(scope)` from commit messages
- **Breaking Changes** — Detects `BREAKING CHANGE` in body or `!` in subject
- **GitHub Links** — Links each entry to the commit on GitHub
- **Prepend Mode** — Run repeatedly; new versions prepend to existing `CHANGELOG.md`
- **Dry-run** — Preview before writing with `--dry-run`

## Install

```bash
# Option 1: Clone and run directly
git clone https://github.com/yourname/changelog-generator
cd changelog-generator
./changelog.sh

# Option 2: Copy the script to your project
curl -o changelog.sh https://raw.githubusercontent.com/yourname/changelog-generator/main/changelog.sh
chmod +x changelog.sh
./changelog.sh
```

## Usage

```bash
# Generate from latest tag (default)
./changelog.sh

# Generate from specific tag
./changelog.sh --since v2.0.0

# Preview without writing
./changelog.sh --dry-run

# Custom output file
./changelog.sh --output CHANGES.md

# Show help
./changelog.sh --help
```

## Commit Format

Works with [Conventional Commits](https://www.conventionalcommits.org/):

| Prefix | Section |
|--------|---------|
| `feat:` | Added |
| `fix:` | Fixed |
| `perf:`, `refactor:`, `chore:`, `docs:`, `style:`, `test:`, `build:`, `ci:` | Changed (hidden if only these) |
| `revert:` | Removed |
| `BREAKING CHANGE:` in body or `!` in subject | Added (marked ⚠️ BREAKING) |

Examples:
```bash
feat(parser): add conventional commit parsing
fix: handle empty commit range
refactor: improve categorization logic
feat!: drop Node 12 support
```

## Requirements

- `bash` (3.2+)
- `git` (any recent version)

No external dependencies.

## License

MIT
