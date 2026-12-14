# generate-changelog

Generates a structured `CHANGELOG.md` from your git history — commits since
the last tag, auto-categorized into **Added / Fixed / Changed / Removed**,
with breaking changes called out. Output follows the
[Keep a Changelog](https://keepachangelog.com) format.

Works as a plain bash script or as a Claude Code skill (`/generate-changelog`).

**Dependencies:** bash ≥ 3.2, git, coreutils (`date`, `tr`, `mv`). Nothing else.

## Setup — 3 steps

1. Install the skill where Claude Code looks for project skills:

   ```bash
   mkdir -p .claude/skills
   cp -r /path/to/skills/generate-changelog .claude/skills/
   ```

2. Run it from the root of any git repository:

   ```bash
   bash ".claude/skills/generate-changelog/changelog.sh"
   ```

3. Review `CHANGELOG.md` (or preview first with `--stdout`).

That's it — no other dependencies.

## Claude Code skill

With Claude Code, ask for `/generate-changelog` (or "update the changelog"):
the agent loads [`.claude/skills/generate-changelog/SKILL.md`](SKILL.md) and
runs the script for you via `bash "${CLAUDE_SKILL_DIR}/changelog.sh"` (the
official skill-directory variable, quoted so paths with spaces work), showing
the draft before writing anything.

## Existing changelogs are preserved

If the output file already exists and looks like a changelog (has a
`# Changelog` header), the script **merges**: the section for the current
`--version` is replaced, older releases are kept, and the write is atomic
(temp file + rename). If the file exists but is not a changelog, the script
refuses to write (exit 1) unless `--force` is passed.

## Usage

```bash
bash changelog.sh                 # commits since the last tag -> ./CHANGELOG.md
bash changelog.sh --stdout        # preview on stdout, write nothing
bash changelog.sh --from v1.2.0 --to HEAD --version 1.3.0
bash changelog.sh --to v2.0.0     # range ends AT tag v2.0.0 (base = previous tag)
```

| Flag | Default | Description |
|------|---------|-------------|
| `--from <ref>` | most recent tag reachable from `--to` | start ref, exclusive |
| `--to <ref>` | `HEAD` | end ref; if it names a tag, the range ends at that tag |
| `--first-parent` | off | follow only the first parent (tag discovery + history) |
| `--version <name>` | `Unreleased` | version label in the header |
| `-o, --output <file>` | `./CHANGELOG.md` | output path |
| `--stdout` | off | print instead of writing |
| `--force` | off | overwrite the output file instead of merging |
| `--include-merges` | off | include merge commits (always under "Changed") |
| `--include-chore` | off | include chore/ci/build/test/style commits under "Other" |

## How commits are categorized

- **Conventional Commits** are parsed natively:
  - `feat:` → Added, `fix:` → Fixed, `remove:`/`delete:` → Removed
  - `perf:`, `refactor:`, `revert:`, `docs:` and other known types → Changed
  - `chore:`, `ci:`, `build:`, `test:`, `style:` → skipped (with `--include-chore`: "Other")
  - scope `feat(api): …` is kept as a **bold prefix**
  - `!` after the type, or a `BREAKING CHANGE:` / `BREAKING-CHANGE:` footer
    line (exact token at line start) → listed under **Breaking changes**,
    regardless of the type or of the chore filter
- **Plain commits** fall back to first-word keywords: `add…` → Added,
  `fix…`/`repair…`/`correct…`/`prevent…`/`preserve…`/`port…`/`patch…` →
  Fixed, `remove…`/`drop…`/`delete…`/`disable…` → Removed, everything else
  → Changed. A `prefix:` or `prefix(scope):` lead-in is stripped before the
  keyword check ("sessions: fix hooks type" → Fixed).
- Merge commits are excluded by default; with `--include-merges` they are
  always listed under **Changed** (their subject is not parsed as a type).

### Classifier limits (known, by design)

The keyword fallback is a heuristic, not a truth engine:
- A commit whose *intent* is a fix but whose first word is neutral
  ("Update the guide", "Move the pin") lands in Changed.
- Verbs like `prevent`/`preserve`/`port` are fix-like in most projects but
  can introduce features elsewhere; the keyword list errs toward Fixed for
  those words.
- Unknown `word:` lead-ins that are not Conventional types are treated as
  plain messages.
If accuracy matters, use Conventional Commits (`fix: …`) — the parser is
exact for those.

## Edge cases handled

- **Repo without tags** → warns and uses the full history.
- **Shallow clone** → warns and suggests `git fetch --unshallow`.
- **Tag on a merged side branch** → the default tag pick can make the range
  empty; use `--from <older-tag>` or `--first-parent`.
- **No commits since the last tag** → exits cleanly without writing a file.
- **Multi-line bodies, huge bodies, control characters** → parsed safely
  (NUL-delimited git stream; breaking-footer detection is pure bash, no
  grep/pipe).
- **HTML in subjects** (`<input>`, `<!-- … -->`) → escaped so Markdown
  rendering is not broken.

## Tests

A zero-framework regression suite lives in [`tests/run-tests.sh`](../../tests/run-tests.sh):
it builds throwaway git repos and verifies categorization, breaking-change
detection, `--to` ref handling, changelog preservation/`--force`, merge
handling and the edge cases above. Run:

```bash
bash tests/run-tests.sh
```

## Sample

See [`examples/CHANGELOG-requests-v2.34.0.sample.md`](../../examples/CHANGELOG-requests-v2.34.0.sample.md)
for real output generated on [psf/requests](https://github.com/psf/requests).
Note: the date in the header is the generation date, not the original
release date.