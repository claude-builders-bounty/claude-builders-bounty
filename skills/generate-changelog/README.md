# Generate changelog

Generate a deterministic Markdown changelog from local Git history, grouped into
**Added**, **Fixed**, **Changed**, and **Removed**. The Python engine and Bash wrapper
need Git and Python 3.10+; there are no third-party packages, API calls, or model calls.
Linux and macOS are supported; on Windows use Python directly with Git on PATH.

## Setup in three steps

1. Copy this whole directory into your project's `.claude/skills/` directory
   (create the parent if needed). Keep the engine beside `changelog.sh` and `SKILL.md`.
2. From the project directory, preview:
   `bash .claude/skills/generate-changelog/changelog.sh --dry-run`.
3. Generate:
   `bash .claude/skills/generate-changelog/changelog.sh`, or invoke
   `/generate-changelog` in Claude Code after it loads the installed skill.

You can also run the downloaded directory directly; no installation is required:

```bash
bash /path/to/generate-changelog/changelog.sh --repo /path/to/project --dry-run
python3 /path/to/generate-changelog/generate_changelog.py --help
```

In the original bounty checkout, `bash scripts/changelog.sh` remains a compatibility
entry point and delegates to this same engine.

## Arguments

| Argument | Behavior |
| --- | --- |
| `--repo PATH` | Git working tree; default current directory |
| `--since REF` | Exclusive ancestor commit/tag; not a date or revision range |
| `--until REF` | Inclusive commit/tag; default HEAD |
| `--output PATH` | Default CHANGELOG.md; relative paths resolve against repository root |
| `--dry-run` | Print the complete proposed document to stdout; no file writes |
| `--include-merges` | Include commits with multiple parents |
| `--help` | Print CLI usage |

```bash
bash changelog.sh --repo /path/to/project --since v1.0 --until v1.1 --dry-run
bash changelog.sh --repo /path/to/project --output CHANGELOG.review.md
```

Success returns 0; repository, history, or output errors return 1; invalid CLI
arguments return 2. Diagnostics and counts go to stderr. Dry-run stdout is Markdown.

## History and classification

The default base is `git describe --tags --abbrev=0 <endpoint>`: Git's nearest
reachable tag, including annotated and lightweight tags, rather than the highest
semantic version or most recently created tag anywhere. An exact tag at HEAD has
no subsequent commits. Without a reachable tag, include full reachable history.
References are resolved to commit IDs before reading the range. No fetch occurs.

| Commit type | Category |
| --- | --- |
| feat, feature | Added |
| fix, bugfix, hotfix, security | Fixed |
| remove, delete, drop | Removed |
| refactor, perf, docs, chore, build, ci, test, style, deps, deprecate, revert | Changed |
| Unknown type or message | Changed |

Recognize `type(scope)!: description` and body lines beginning `BREAKING CHANGE:`
or `BREAKING-CHANGE:`. Mark breaking changes without discarding the primary category.
For plain subjects, match leading add/introduce/implement/create, fix/resolve/repair/patch,
or remove/delete/drop verbs and common inflections. Conventional types take precedence.
Deprecation and reverts remain Changed; neither necessarily removes functionality.

Actual merge commits are excluded by parent count unless requested; squash commits
are retained. Distinct commits with duplicate subjects remain separate. Entries use
oldest-first topological order within each category, scopes, and 12-character commit
references. Public GitHub HTTPS/SSH origin URLs produce full commit links; other
origins produce plain hashes without disclosing remote credentials. Commit content
is escaped for Markdown/HTML. Git history is never modified or executed.

## Safe updates and limits

An undated Unreleased section lives between `generate-changelog:start` and
`generate-changelog:end` HTML comments. Reruns replace that block and preserve all
surrounding bytes. Existing release history and introduction text remain intact.
An unchanged document is not rewritten. Writes use a temporary file in the destination
directory and atomic replacement; existing permissions are retained.

Manual Unreleased sections, malformed markers, unfamiliar file titles, output symlinks,
missing output directories, invalid/nonancestor revisions, and shallow clones fail
without changing the destination. Empty repositories fail explicitly. An empty selected
range produces a clear no-changes section. Run the suggested unshallow command yourself
if needed; the generator never contacts a remote. Bare repositories are not supported.

Categorization is a documented heuristic, not a semantic analysis of diffs. Review
the draft before releasing it. There is no automatic version bump, release publishing,
revert cancellation, subject deduplication, or concurrent-writer locking. A final
content recheck detects edits made before replacement, but callers should serialize
simultaneous writers. Do not manually edit inside the generated block.

## Tests and real sample

From the bounty repository root:

```bash
python3 -m unittest discover -s skills/generate-changelog/tests -p 'test_*.py' -v
bash -n skills/generate-changelog/changelog.sh
bash skills/generate-changelog/examples/reproduce.sh --verify
```

The unittest suite is offline and uses temporary repositories. It covers categories,
breaking bodies, golden output, tags and branch reachability, explicit ranges, merges,
duplicate subjects, escaping, file preservation, reruns, failure cleanup, and CLI parity.

[REAL_REPO_CHANGELOG.md](examples/REAL_REPO_CHANGELOG.md) is actual output from
[pallets/markupsafe](https://github.com/pallets/markupsafe), with immutable endpoints,
counts, runtime versions, and a SHA-256 digest in [provenance.json](examples/provenance.json).
The reproduction script clones Git data only; it never runs MarkupSafe code.
It compares generated bytes and digest, and needs network access unless passed
`--repo /path/to/a/full/markupsafe/clone`. The [golden fixture](tests/golden/categorized.md)
separately demonstrates all four categories without altering the real sample.

## Bounty acceptance evidence

| Requirement | Artifact |
| --- | --- |
| Bash or slash-command entry | changelog.sh and SKILL.md |
| Commits after last tag | Git integration tests and history() |
| Four categories | Classification tests and golden fixture |
| Formatted CHANGELOG.md | Golden comparison and safe-update tests |
| Tested on a real GitHub repository | Real sample, provenance, and reproduce.sh |
| At most three setup steps | Three-step setup above |
