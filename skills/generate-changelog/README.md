# generate-changelog

Generates a structured `CHANGELOG.md` from your git history — commits since
the last tag, auto-categorized into **Added / Fixed / Changed / Removed**,
with breaking changes called out. The layout is inspired by
[Keep a Changelog](https://keepachangelog.com).

Works as a plain bash script or as a Claude Code skill (`/generate-changelog`).

**Dependencies** include Bash 3.2 or newer, Git, awk and standard utilities
(`date`, `tr`, `mktemp`, `chmod`, `stat`, `rm`, `mv`).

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

## Claude Code skill

With Claude Code, ask for `/generate-changelog` (or "update the changelog"):
the agent loads [`.claude/skills/generate-changelog/SKILL.md`](SKILL.md) and
runs the script for you via `bash "${CLAUDE_SKILL_DIR}/changelog.sh"` (the
official skill-directory variable, quoted so paths with spaces work), showing
the draft before updating the changelog.

## Updating an existing changelog

Preview the generated section with `--stdout`. It omits the existing file.
When writing, the script looks for a line containing exactly `# Changelog`.
It inserts a new version after the introduction, before the first level-two
heading or the final reference definitions.

A matching section is **replaced in place, including manual notes**.
For example, `--version 1.2` matches `## 1.2` and `## [1.2]`, with an optional
suffix beginning with ` - ` (usually a date). The same rules apply to
the default `Unreleased`. Brackets are retained. Replacement ends at the
next level-two heading or the end of the file. In the last section, the
first link definition such as `[1.2]: URL` and everything after it are kept.
The first line sets LF or CRLF for the merged file.

For reliable updates, put `##` at the start of the line. Spaces or tabs
can separate it from the title. Headings indented by up to three spaces
still mark section boundaries. After a list, a matching heading indented
by two or three spaces might belong to a list item, even after a blank
line. Move the heading to the left margin if it starts a release.

**The script refuses structurally ambiguous updates.** It exits with
status 1 and leaves the original file untouched. Use `--stdout` to get
the draft for a manual update. The line parser ignores examples inside
top-level backtick or tilde fences. It cannot fully parse nested Markdown
or HTML. These patterns can stop a merge even in valid documents.

- Code fences on list markers or possible list continuations, unclosed
  fences, and matching headings that may be inside lists.
- Multiline HTML comments and possible multiline link labels. Single-line
  reference labels may contain escaped brackets such as `[pkg\]]: /docs`.
- Possible Setext headings. Leave a blank line before a horizontal rule
  made of hyphens so it cannot be mistaken for an underline.

A missing `# Changelog` header or multiple matches also stop the update.

`--force` replaces the **entire file**. Directories, symlinks and other
non-regular targets are rejected even with `--force`. The script writes a
temporary file beside the destination, copies existing permission bits
where supported and renames it into place. On Windows the replacement can
inherit the directory's permissions and lose custom file ACLs. A failed
`git log`, an empty range or a range with no visible entries leaves the
destination untouched.

## Usage

```bash
bash changelog.sh                 # commits since the last tag -> ./CHANGELOG.md
bash changelog.sh --stdout        # preview the generated section
bash changelog.sh --from v1.2.0 --to HEAD --version 1.3.0
bash changelog.sh --to v2.0.0     # range ends AT tag v2.0.0 (base = previous tag)
```

| Flag | Default | Description |
|------|---------|-------------|
| `--from <ref>` | most recent tag reachable from `--to` | start ref, exclusive |
| `--to <ref>` | `HEAD` | end ref; a tag such as `v2.0.0` or `refs/tags/v2.0.0` defaults to the previous tag as base |
| `--first-parent` | off | follow only the first parent (tag discovery + history) |
| `--version <name>` | `Unreleased` | version label, trimmed of surrounding whitespace and required to be nonblank |
| `-o, --output <file>` | `./CHANGELOG.md` | output path |
| `--stdout` | off | print the draft without updating the destination |
| `--force` | off | overwrite the output file instead of merging |
| `--include-merges` | off | include merge commits (always under "Changed") |
| `--include-chore` | off | include chore/ci/build/test/style commits under "Other" |

Option values starting with a dash are rejected. For a filename such as
`-file.md`, use `-o ./-file.md`.

## How commits are categorized

- **Conventional Commits** are parsed natively:
  - `feat:` → Added, `fix:` → Fixed, `remove:`/`delete:` → Removed
  - `perf:`, `refactor:`, `revert:`, `docs:` and other known types → Changed
  - `chore:`, `ci:`, `build:`, `test:`, `style:` → skipped (with `--include-chore`: "Other")
  - scope `feat(api): …` is kept as a **bold prefix**
  - `!` after the type or scope (including `security(api)!:`), or a `BREAKING CHANGE:` / `BREAKING-CHANGE:` footer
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

The keyword fallback uses heuristics.
- A commit whose *intent* is a fix but whose first word is neutral
  ("Update the guide", "Move the pin") lands in Changed.
- Verbs like `prevent`/`preserve`/`port` are fix-like in most projects but
  can introduce features elsewhere; the keyword list errs toward Fixed for
  those words.
- Unknown `word:` lead-ins that are not Conventional types are treated as
  plain messages.

The parser checks subject patterns and body lines. It does not validate
the full Conventional Commits grammar or distinguish a quoted footer at
the start of a line from a real one. Review the draft before publishing.

## Edge cases handled

- **Repo without tags** → warns and uses the full history.
- **Shallow clone** → warns and suggests `git fetch --unshallow`.
- **Tag on a merged side branch** → the default tag pick can make the range
  empty; use `--from <older-tag>` or `--first-parent`.
- **Empty or fully filtered range** → exits cleanly without writing a file.
- **Multi-line bodies, huge bodies, control characters** → parsed safely
  (NUL-delimited git stream; breaking-footer detection is pure bash, no
  grep/pipe).
- **Angle brackets in subjects and scopes** are backslash escaped.
  Review other Markdown markup before publishing.

## Tests

A zero-framework regression suite lives in [`tests/run-tests.sh`](../../tests/run-tests.sh):
it builds throwaway git repos and verifies categorization, breaking-change
detection, `--to` ref handling, changelog preservation/`--force`, merge
handling and the edge cases above. The symlink and mode checks report
`SKIP` when the test filesystem lacks those features. Run the suite with

```bash
bash tests/run-tests.sh
```

To include the signed-commit check against the sample, point `REQUESTS_REPO`
at a full local clone of Requests. The test enables `log.showSignature` in a
temporary clone and compares the generated Markdown with the sample,
allowing for the generation date.

```bash
REQUESTS_REPO=/path/to/requests bash tests/run-tests.sh
```

## Sample

See [`examples/CHANGELOG-requests-v2.34.0.sample.md`](../../examples/CHANGELOG-requests-v2.34.0.sample.md)
for real output generated on [psf/requests](https://github.com/psf/requests).
The sample uses the custom range `v2.33.0..v2.34.0`. Omitting `--from`
would select `v2.34.0.dev1` as the base. The header shows the generation date.
