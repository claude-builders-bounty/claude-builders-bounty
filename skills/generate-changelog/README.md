# Git changelog generator

1. Have Git, Bash and Python 3.8+ available.
2. From the repository root, run `bash /path/to/changelog.sh` (or add `--output NOTES.md`).
3. Review the generated Unreleased section before committing the file.

The generator uses the nearest reachable tag and excludes merge commits while including commits introduced by merges. With no reachable tags it uses the full available history. It replaces only its marked section, and rejects an existing manual Unreleased section. Untagged commit descriptions are heuristic and should be reviewed.

Run `python3 -m unittest -v test_changelog` from this directory.
