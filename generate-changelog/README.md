# Generate a changelog

1. Copy changelog.sh into a Git checkout with full history and tags. Use Bash with Git and awk (Git Bash works on Windows).
2. Run `bash changelog.sh` from the checkout root.
3. Review CHANGELOG.md before committing. Move any hand-written changelog aside first. Reruns replace the generated file.

The range starts after the closest reachable tag selected by git describe --tags, or includes all history if no tags exist in a complete checkout. Merge commits are skipped. Subject prefixes determine Added, Fixed and Removed. Other commits go under Changed. Review ambiguous subjects manually.

sample.md was generated from https://github.com/pallets/itsdangerous/commit/672971d using a depth-60 clone with tag 2.1.x. A different tag set may change the comparison range.
