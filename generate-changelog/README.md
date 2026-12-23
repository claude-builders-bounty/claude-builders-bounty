# Generate Changelog — Claude Code Skill

A bash script that generates a structured `CHANGELOG.md` from git history.

## Usage

```bash
bash changelog.sh [output_file]
```

Defaults to `CHANGELOG.md`. Fetches commits since the last git tag and
categorizes them into Added / Fixed / Changed / Removed.

## Install (3 steps)

1. Copy `changelog.sh` to your project root.
2. Make it executable: `chmod +x changelog.sh`
3. Run: `bash changelog.sh`

## License

MIT
