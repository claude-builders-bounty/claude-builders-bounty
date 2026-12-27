# Git changelog generator

1. Copy `changelog.sh` into a Git working tree with full history and tags. Requires Bash, Git 2.15+, awk, grep and mktemp.
2. Back up and move aside any existing unmanaged CHANGELOG.md. Run `bash changelog.sh` from the repository root.
3. Review CHANGELOG.md. Keep released notes below the end marker. Rerunning replaces only the generated block.

The range starts after the nearest reachable tag selected by `git describe --tags --abbrev=0` and ends at HEAD. Without tags, it includes all commits. Fetch tags and history before running. Merge commits are skipped. Subject prefixes such as feat, fix and remove determine categories. Unrecognized subjects go under Changed. Review ambiguous subjects and Markdown before publishing.

## Verification

Run `bash test.sh` to check the no-tag case, empty range, tag boundary, four categories, escaping, repeated generation, retained release notes and protection of unmanaged files.

[SAMPLE.md](SAMPLE.md) was generated in a disposable checkout of [standard-version](https://github.com/conventional-changelog/standard-version/compare/v9.4.0...61b41fa47ef690f55b92e2edb82fe554e3c1e13a) at 61b41fa, after moving its existing changelog aside. The range since v9.4.0 contains one feature and two fixes.
