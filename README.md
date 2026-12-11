# Generate Changelog — Claude Code Skill

A Claude Code skill (plus a standalone Bash script) that generates a
structured `CHANGELOG.md` from a project's git history, categorised into
**Added / Fixed / Changed / Removed**. It works on repos with conventional
commits *and* on repos without them, on repos with tags *and* on repos
without tags, and it is idempotent: re-running it updates the changelog
instead of duplicating it.

## Setup

1. Copy `skills/generate-changelog/` into your Claude Code skills directory
   (`~/.claude/skills/`), or copy `changelog.sh` into your project.
2. Run `/generate-changelog` in Claude Code, or `bash changelog.sh` in your
   repo.
3. Open the generated `CHANGELOG.md` — done.

## How it works

- **Range:** commits since the last tag (`git describe --tags --abbrev=0`),
  falling back to the first commit (`git rev-list --max-parents=0 HEAD`)
  when a repo has no tags.
- **No duplicates:** merge commits are excluded (`--no-merges`), so
  squash-merge PR titles do not duplicate real entries.
- **Categorisation:** conventional-commit prefixes first (`feat:` → Added,
  `fix:` → Fixed, `refactor:`/`perf:`/`chore:` → Changed,
  `remove:`/`deprecate:`/breaking → Removed), then a keyword fallback over
  the subject line. Unmatched commits go to **Changed**, so no commit is
  ever silently dropped.
- **Idempotent:** the generated section lives between
  `<!-- changelog:start -->` / `<!-- changelog:end -->` markers; re-running
  updates that section instead of appending a copy.

See [`TESTS.md`](TESTS.md) for the real-repo test results and
[`examples/SAMPLE-CHANGELOG.md`](examples/SAMPLE-CHANGELOG.md) for a sample
output generated from a real GitHub repository.
