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
It inserts a new version after the introduction, before the next `#` or
`##` heading or the final reference definitions.

A matching level-two section is **replaced in place, including manual notes**.
For example, `--version 1.2` matches `## 1.2` and `## [1.2]`, with an optional
suffix beginning with ` - ` (usually a date). The same rules apply to
the default `Unreleased`. Brackets are retained. The next `#` or `##` heading
ends the replacement. A release written as `# 1.2` is protected but cannot
itself be updated by version. In the last section, the first link definition
such as `[1.2]: URL` and everything after it are kept. The first line sets
LF or CRLF for the merged file.

Put headings at the left margin, with spaces or tabs before the title.
Up to three leading spaces are recognized. If the heading immediately
after the draft has two or three leading spaces, the script removes those
spaces so the heading stays outside the last generated bullet. If that
heading or the target might already belong to a list, the merge stops.

**Structurally ambiguous updates exit with status 1 and leave the file
untouched.** Use `--stdout` to get the draft for a manual update. The
line parser skips examples inside top-level backtick and tilde fences.
It treats inline code such as ```` ```foo``` ```` in a bullet as text.

List fences and standalone HTML opening tags such as `<code>` or `<section>`
can hide release boundaries. For `pre`, `iframe`, `div`, `details`, `textarea`,
`script` and `style`, even a line starting with an opening or closing tag
triggers this check. A one-line `<div align="center">My project</div>` in
the introduction can therefore stop a merge.

Other [CommonMark type 6 tags](https://spec.commonmark.org/0.31.2/#html-blocks)
such as `section` or `main` can also start a block with text on the same line
or attributes on the next. If a nonblank line follows, the script treats
the remaining history as opaque, even if the tag already closed. A line
like `<section>Welcome</section>` followed by a blank line is safe.

The script can insert or refresh a version above these blocks when it can
copy the remaining history intact. It stops if it encounters one before
the insertion point, inside the section being replaced, or before another
possible match.
A separate paragraph at the left margin after a blank line ends a list.

This is a partial Markdown parser. Even valid documents can trigger a
refusal for unclosed fences, multiline HTML comments, possible multiline
link labels or Setext headings. Single-line labels can contain escaped
brackets such as `[pkg\]]: /docs`. Leave a blank line before a horizontal
rule made of hyphens so it cannot be mistaken for an underline.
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
  If a description would open a tilde fence in a generated bullet, the
  script escapes the first tilde. Review other markup before publishing.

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

For the optional full-document regressions, save these three snapshots
in a directory as [`parcel.md`](https://raw.githubusercontent.com/parcel-bundler/parcel/59484858a1a0bcbb71f74088956bb437a2db6505/CHANGELOG.md),
[`sentry.md`](https://raw.githubusercontent.com/getsentry/sentry-javascript/36039d2242f883450ea5e1e6961e5e380cc5dcbb/CHANGELOG.md)
and [`prisma.md`](https://raw.githubusercontent.com/prisma/prisma/b6405890931ca955a2f9417617444aa7dab33b22/CHANGELOG.md).
The tests work on temporary copies, compare the preserved history and
repeat each update to check that the second run leaves the file unchanged.

```bash
REAL_CHANGELOGS=/path/to/snapshots bash tests/run-tests.sh
```

## Sample

See [`examples/CHANGELOG-requests-v2.34.0.sample.md`](../../examples/CHANGELOG-requests-v2.34.0.sample.md)
for real output generated on [psf/requests](https://github.com/psf/requests).
The sample uses the custom range `v2.33.0..v2.34.0`. Omitting `--from`
would select `v2.34.0.dev1` as the base. The header shows the generation date.
