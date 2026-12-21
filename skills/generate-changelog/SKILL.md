---
name: generate-changelog
description: Generate or update a Keep-a-Changelog CHANGELOG.md from git history. Use when the user asks to generate/update a changelog, write release notes, or summarise commits since a tag.
---

# Generate Changelog

Produce a `CHANGELOG.md` section from `git log` — never invent changes that
are not in the commit history.

## How to run

From the repository root (the script finds the root itself, so any cwd works):

```bash
bash changelog.sh                    # fresh CHANGELOG.md, commits since last tag
bash changelog.sh --update           # prepend new Unreleased section, keep history
bash changelog.sh --tag v1.2.0       # release notes for an existing tag
bash changelog.sh --since v1.2.0     # explicit range start
bash changelog.sh --dry-run          # print the section, write nothing
```

The script bundled with this skill is `changelog.sh` in the same directory.
If it is not present in the target repo, copy it there first
(`scripts/changelog.sh`) or run it by path — it only needs `git` + `bash`.

## Categorisation rules

| Commit type / first word | Section |
|---|---|
| `feat:` (incl. `feat(scope):`) | Added |
| `fix:` | Fixed |
| `refactor:`, `perf:`, `style:`, `docs:`, `chore:`, other conventional types | Changed |
| `revert:`, `remove`, `delete`, `drop`, `deprecate` (first word) | Removed |
| anything else | Changed (fallback, shown verbatim) |

Breaking changes (`feat!:` / `fix(scope)!:`) keep their type's section and
are prefixed with `**Breaking:**`. Section order is always
Added → Fixed → Changed → Removed; empty sections are omitted.

## Workflow

1. Run the script (choose `--update` when a CHANGELOG.md with release
   history already exists, fresh write otherwise).
2. Show the user the generated section / `git diff CHANGELOG.md`.
3. Sanity-check: every bullet has a short hash, pre-tag commits are absent
   in default mode, no commit was paraphrased beyond stripping its
   conventional-commit prefix/scope.
4. Let the user edit wording before committing. Do not commit unless asked.
