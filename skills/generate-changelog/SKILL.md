---
name: generate-changelog
description: Generate a structured CHANGELOG.md from a project's git history, categorised into Added / Fixed / Changed / Removed. Use when the user asks to create, update or regenerate a changelog, release notes, or a summary of commits since the last tag.
---

# Generate Changelog

Create or update a structured `CHANGELOG.md` from the git history of the
current repository.

## How to run it

Prefer the bundled script — it implements every rule below exactly:

```bash
bash changelog.sh [--output CHANGELOG.md] [--range <tag>..HEAD]
```

Run it from the root of the git repository you want to document. If the
script is not available (for example, the user invoked the skill in a repo
without it), follow the manual steps in "Manual fallback" instead.

## Rules

### 1. Determine the range

- Find the last tag with `git describe --tags --abbrev=0`.
- The range is `<tag>..HEAD`.
- If the repo has no tags, `git describe` fails: fall back to the first
  commit with `git rev-list --max-parents=0 HEAD` and use the whole history
  (`HEAD`).
- Never invent a tag or a start point.

### 2. Collect commits

```bash
git log <range> --no-merges --pretty=format:'%s|%h'
```

- Exclude merge commits (`--no-merges`): on squash-merge repos the merge
  subject is the PR title and would otherwise duplicate the real entries.

### 3. Categorise every commit

Categorise by conventional-commit prefix first, then by a keyword fallback
over the subject line for repos that do not use conventional commits.
**Every commit must land in exactly one category — never drop a commit
silently.** Unmatched subjects go to **Changed**.

| Subject | Category |
|---|---|
| `feat:` / `feat(scope):` | Added |
| `fix:` / `fix(scope):` | Fixed |
| `refactor:`, `perf:`, `chore:`, `docs:`, `style:`, `test:`, `build:`, `ci:`, `revert:` | Changed |
| `remove:`, `deprecate:`, `drop:`, `BREAKING CHANGE`, `feat!:` / `fix!:` (breaking) | Removed |
| Keyword fallback: update / upgrade / improve / require / bump / migrate | Changed |
| Keyword fallback: add / new / introduce / implement / support / feature | Added |
| Keyword fallback: fix / bug / patch / resolve / correct | Fixed |
| Keyword fallback: remove / delete / drop / deprecate / discard | Removed |
| Anything else | Changed |

### 4. Write the output

- Write to `CHANGELOG.md` (or the `--output` path) with this structure:

```markdown
# Changelog

All notable changes to this project are documented in this file.

<!-- changelog:start -->
## [Unreleased] - YYYY-MM-DD

_Changes since <tag or "first commit <hash>"> (N commit(s), merge commits excluded)._

### Added

- <subject> (<short hash>)

### Fixed

- <subject> (<short hash>)

### Changed

- <subject> (<short hash>)

### Removed

- <subject> (<short hash>)
<!-- changelog:end -->
```

- Only include a category section when it has at least one entry.
- Keep the subject line verbatim; only the category is derived from it.
- If there are no commits in the range, write "No changes since …" inside
  the section instead of empty categories.

### 5. Idempotency

The generated section lives between `<!-- changelog:start -->` and
`<!-- changelog:end -->` markers. On every run:

- If the markers already exist, replace only the content between them and
  keep everything else in the file untouched.
- If they do not exist, create the file with a `# Changelog` header and the
  generated section.
- Running the command twice in a row must produce an identical file
  (verify with `diff`).

## Manual fallback

If `changelog.sh` is unavailable, implement the same rules with git commands
directly: derive the range as in rule 1, collect commits as in rule 2,
categorise as in rule 3, and write the file as in rules 4–5. Do not use a
different categorisation scheme, and do not drop unmatched commits.

## Verification

After generating, confirm:

1. The file exists and is valid Markdown with the four possible category
   headings in the order Added, Fixed, Changed, Removed.
2. The number of bullet entries equals the number of commits returned by
   `git log <range> --no-merges --oneline | wc -l`.
3. Running the generation a second time leaves the file byte-identical.
