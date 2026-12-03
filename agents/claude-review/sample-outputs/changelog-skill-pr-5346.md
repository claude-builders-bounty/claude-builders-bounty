<!-- claude-review: https://github.com/claude-builders-bounty/claude-builders-bounty/pull/5346 -->
> **PR**: claude-builders-bounty/claude-builders-bounty#5346 — feat: generate-changelog skill — auto CHANGELOG.md from git history
> **Author**: @armorbreak001

## Summary
This PR adds a Claude Code skill (`skills/generate-changelog/SKILL.md`) plus a
129-line bash script (`changelog.sh`) that generates a Keep-a-Changelog-style
`CHANGELOG.md` from commits since the last git tag. Commits are classified into
Added/Fixed/Changed/Removed via conventional-commit prefixes and file-name
heuristics.

## Identified Risks
- **Commit parsing is fragile**: `git log --pretty='===COMMIT===|%s|%b'` emits
  multi-line bodies, but the `while read` loop treats every body line as a new
  commit entry — body fragments get classified as "Changed" and pollute the
  changelog.
- **`classify()` won't match scoped conventional commits**: patterns like
  `feat\:*` fail on `feat(auth): ...` or `feat: ...` written as `feat(scope):`,
  so most real-world conventional commits fall through to "Changed".
- **Overwrites `CHANGELOG.md` unconditionally**: `cp "$OUTFILE" CHANGELOG.md`
  destroys any hand-edited changelog and never merges under `[Unreleased]`,
  despite the docs implying a starting point for manual edits.
- **`--since` is not validated**: a bad tag makes `git log` fail silently
  (`|| true`), producing "No commits found" instead of an error.
- **Duplicate issue refs**: the subject is emitted verbatim and `#NNN` is
  appended again when found in the raw line, so `feat: x (#12)` becomes
  `- feat: x (#12) #12`.
- **Predictable `/tmp` filenames** (`changelog-input-$$`) are a minor
  symlink/temp-file risk on shared systems.

## Improvement Suggestions
- Use a record separator that cannot appear in commit text, e.g.
  `git log --format='%x1e%B%x1f'` or `-z`, instead of `|` delimiters.
- Anchor and extend `classify()` patterns: `feat(*)`, `feat:`, `feat(scope):`,
  and match on the first token before `:`/`(`.
- Prepend new entries under `## [Unreleased]` of an existing `CHANGELOG.md`
  rather than overwriting the file.
- Validate `BASE_REF` with `git rev-parse --verify` and exit non-zero with a
  clear message when it does not resolve.
- Add a `--dry-run`/`--check` mode and a small test script covering scoped
  commits, merge commits, and bodies containing `|`.

## Confidence
Medium — the script is short and readable, but the parsing approach will
produce incorrect output on common commit styles, and there is no test
evidence in the PR.
