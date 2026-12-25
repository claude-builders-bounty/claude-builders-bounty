---
name: generate-changelog
description: Generate a structured CHANGELOG.md from git history since the last tag, categorized into Added, Fixed, Changed, and Removed. Use when the user asks to create a changelog, summarize recent commits, or draft release notes from git history.
---

# /generate-changelog Skill

Run this skill to inspect recent git commits since the last tag and generate a structured `CHANGELOG.md` draft.

## Instructions
1. Run `bash skills/generate-changelog/changelog.sh` from the target repository. Requires Git, Bash, and Python 3.9+; no network call, API key, package install, or LLM invocation is needed.
2. The script selects the nearest tag reachable from HEAD (`git describe --tags --abbrev=0 HEAD`) and reads the exclusive `tag..HEAD` range. With no reachable tag it includes the entire available history.
3. Commits are categorized by prefix: `feat` / `add` / `added` → Added, `fix` / `fixed` / `bugfix` → Fixed, `remove` / `removed` / `delete` → Removed, everything else → Changed. Conventional Commits scopes and `!` are supported; `!` or a `BREAKING CHANGE:` / `BREAKING-CHANGE:` body footer adds a **BREAKING** marker. Merge commits and reverts are kept as Changed.
4. Output is an `Unreleased` section written to `CHANGELOG.md`. An existing file is refused unless `--force` is given. Useful options: `--stdout` (preview without writing), `--repo <path>`, `--output <file>`, `--since <ref>`, `--force`.
5. The script reads local history only: fetch tags/history first (`git fetch --unshallow` for shallow clones). It never fetches, executes repository code, or modifies Git state.

## Verification
Run the test suite from the repository root:

```bash
python3 -m unittest discover -s skills/generate-changelog/tests -v
bash -n skills/generate-changelog/changelog.sh
```

The integration tests create real temporary Git repositories; no mocks or network are required. A real-repo sample output is in `skills/generate-changelog/examples/click-CHANGELOG.md` (see `examples/README.md` for reproduction details). Review the generated draft before release; the tool produces a release draft rather than merging into an existing historical changelog.
