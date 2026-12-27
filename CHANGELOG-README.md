# Git changelog generator

1. Install Git and Python 3.8+ and fetch tags in a complete repository.
2. From the repository root run `bash /path/to/changelog.sh` or `python changelog.py` if copied here.
3. Review CHANGELOG.md. Existing files are protected. Use `--output next.md` to choose a new file.

Uses Git's nearest reachable tag and includes all later commits, including merges. Without a reachable tag it reads all available history. The first word determines the group. Unrecognized subjects go under Changed. Review commit text before publishing.

SAMPLE.md was generated from https://github.com/sindresorhus/is at ebf76d9 using the Python entry point with 80 commits of history available. Reproduce with that revision and tag v8.1.0 present.
