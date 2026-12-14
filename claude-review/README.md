# claude-review

AI code review for GitHub pull requests, from the CLI (or a GitHub Action).

`claude-review` takes a pull request URL, fetches the PR metadata and diff
from the GitHub REST API, builds a review prompt, and asks Claude to answer
with a **strict JSON structure**: 2-3 summary sentences, a risk list, a
suggestion list and an enumerated confidence score. Python validates that
structure and renders the final Markdown comment, so the required format is
guaranteed by the tool itself:

```markdown
## Summary of changes
(2-3 sentences)

## Identified risks
- ...

## Improvement suggestions
- ...

**Confidence score:** Low | Medium | High
```

The model never writes the Markdown directly, so malformed reviews (wrong
section order, empty sections, invalid confidence values, prose instead of
JSON) are rejected: the tool retries once with a corrective instruction and
exits with a clear error if the output is still invalid. Model instructions
and pull request data are kept separate in the prompt: the PR content sits
between explicit BEGIN/END markers and is labelled untrusted.

Submission for [issue #4](https://github.com/claude-builders-bounty/claude-builders-bounty/issues/4) (claude-builders-bounty).

---

## Requirements

- Python 3.8+ (standard library only - no pip install needed)
- One of:
  - the **Claude Code CLI** installed and logged in (`claude` on your PATH) -
    uses your existing Claude subscription, no API key needed; **or**
  - an `ANTHROPIC_API_KEY` environment variable for the Anthropic API backend.
- Optionally the `gh` CLI (authenticated) or a `GITHUB_TOKEN` environment
  variable: used automatically for higher GitHub API rate limits and required
  for `--post`.

The backend is auto-detected: the Claude Code CLI is preferred when present,
otherwise the API backend if `ANTHROPIC_API_KEY` is set. Force one with
`--backend claude` or `--backend api`.

## Installation

The tool is a single self-contained Python script. From the repository root
you can always run it as:

```sh
python claude-review/claude-review --pr https://github.com/owner/repo/pull/123
```

To get a `claude-review` command directly on your PATH:

**macOS / Linux**

```sh
chmod +x claude-review/claude-review
mkdir -p ~/.local/bin
cp claude-review/claude-review ~/.local/bin/claude-review
claude-review --pr https://github.com/owner/repo/pull/123
```

(or symlink it instead of copying, so git updates are picked up:
`ln -s "$PWD/claude-review/claude-review" ~/.local/bin/claude-review`)

**Windows (PowerShell)**

```powershell
# one-off profile alias
Add-Content -Path $PROFILE -Value 'function claude-review { python "C:\path\to\repo\claude-review\claude-review" @args }'
```

or copy the script to a folder on your PATH as `claude-review.cmd` containing
`@python "%~dp0\claude-review" %*` (adjusting the path), then run
`claude-review --pr ...`.

There is nothing to pip-install: the script has no third-party dependencies
(`pipx` is not needed).

## Usage

```
claude-review --pr URL [options]
```

Accepted PR reference formats (only the `github.com` host is accepted; query
strings and fragments are ignored):

- `https://github.com/owner/repo/pull/123`
- `github.com/owner/repo/pull/123`
- `owner/repo#123`
- `owner/repo/pull/123`
- `123` together with `--repo owner/repo` (the repo must be exactly two
  components, `owner/repo`)

### Options

| Option | Description |
|--------|-------------|
| `--pr URL` | Pull request to review (required). |
| `--repo owner/repo` | Repository to use when `--pr` is a bare number. |
| `--backend {auto,claude,api}` | Force the LLM backend (default: `auto` detection). |
| `--model MODEL` | Model for the API backend (default `claude-sonnet-5-5`; the previous `claude-sonnet-4-5` was retired on 2026-11-30) or for the Claude CLI. |
| `--dry-run` | Print the constructed prompt and exit; calls no LLM. Useful to inspect what the model will see. |
| `--post` | Post the review as a comment on the PR (needs `gh auth` or `GITHUB_TOKEN`). Idempotent: a previous `claude-review` comment is updated, not duplicated. |
| `--header TEXT` | Header line prepended when posting with `--post`. |
| `--output PATH` | Also write the review to a file. |
| `--max-chars N` | Global diff budget in characters (positive integer, default 150000). |
| `--per-file-chars N` | Per-file diff cap in characters (positive integer, default 8000). |
| `--timeout SECONDS` | LLM call timeout (positive integer, default 300). |

### Exit codes

| Code | Meaning |
|------|---------|
| 0 | Success (also for PRs with no reviewable content: empty or binary-only diffs, no LLM call) |
| 2 | Usage error (bad PR reference, non-positive `--max-chars`/`--per-file-chars`/`--timeout`, unwritable output file) |
| 3 | GitHub fetch error (network, timeouts, 404, rate limit, posting failure) |
| 4 | LLM backend error (no backend available, missing API key, timeout, empty response) |
| 5 | Review output failed validation even after the automatic retry |

## Large pull requests

Diff truncation is smart, not naive:

- Changed files are included in order of change volume (additions +
  deletions), so the most substantial changes are always in the prompt.
- Each file's diff is capped individually (`--per-file-chars`).
- The whole diff has a global budget (`--max-chars`, roughly the prompt size
  limit in characters).
- Files that do not fit are still **listed** in a "Files not included"
  section with their stats and the reason, so the reviewer knows what was
  left out. Binary files and files without a patch (e.g. generated lockfile
  changes) are reported the same way.
- File name lists are capped too: at most 150 names per section (then a
  "... and N more file(s), not listed" line) and each name truncated to 200
  characters, so even 3000-file PRs keep the prompt inside the budget.
- A PR that is empty or changes only binary files exits 0 with a message and
  no LLM call.
- Splitting a raw diff: filenames with spaces cannot be recovered from
  git's unquoted `diff --git` header alone (a path may itself contain
  ` b/`). The CLI disambiguates with the GitHub API filenames and falls
  back to the first ` b/` separator, so only paths that literally contain
  ` b/` can be mis-split without the API list.

## GitHub Action

A ready-to-use workflow lives at
[`.github/workflows/claude-review.yml`](https://github.com/claude-builders-bounty/claude-builders-bounty/blob/opire/bounty-4-claude-review/.github/workflows/claude-review.yml).
It runs on every `pull_request` event, reviews the PR with the Anthropic API
backend and posts the result as a comment. To use it in your repository:

1. Copy the workflow into `.github/workflows/claude-review.yml`.
2. Copy the whole `claude-review/` directory into your repository as well
   (the workflow runs `python claude-review/claude-review`), or adjust the
   path in the workflow's `run:` step to wherever you put the script. The
   workflow alone is not enough: it calls the CLI. For `pull_request`
   events the workflow runs the CLI from a checkout of the **base** commit
   (never from the PR merge), so the base branch must contain the
   `claude-review/` directory; use `workflow_dispatch` with the `pr_url`
   input to try it before the branch is merged.
3. Add an `ANTHROPIC_API_KEY` repository secret. Without it the review step
   prints a warning, skips generation and exits 0 - it never blocks the PR.
   Repository secrets are never passed to workflows triggered by pull
   requests **from forks**, so fork PRs are always skipped unless you wire
   the key in another way.
4. The model defaults to `claude-sonnet-5-5` and can be overridden per run
   with the `workflow_dispatch` input `model` (or by editing the workflow
   `env.CLAUDE_REVIEW_MODEL`).
5. The workflow already sets explicit permissions
   (`contents: read`, `pull-requests: write`). For PRs opened **from a
   fork**, GitHub issues a read-only token even when a key is available, so
   the workflow detects fork PRs (GitHub renders the boolean as lowercase
   `"true"`) and **never posts** - the review is still generated and
   uploaded as an artifact. This workflow intentionally does not post on
   fork PRs even with a write-capable token; if you need a comment on a
   fork PR, run the CLI manually with a write-capable token (authenticated
   `gh` or `GITHUB_TOKEN`).
6. For `pull_request` events the checkout targets the **base** commit
   (`github.event.pull_request.base.sha`), so the CLI always runs from
   trusted base code instead of the PR merge, and `persist-credentials:
   false` keeps the checkout credentials out of the workspace git config.

Event data (the PR URL) reaches the tool through environment variables, not
by shell interpolation, and only the review step is `continue-on-error`: a
missing secret or a failed review never blocks a pull request, while
checkout or setup failures still surface. The generated review is uploaded
as an artifact even when posting is skipped (`if-no-files-found: ignore`
covers the skip cases).

## Claude Code sub-agent

The same review is available natively inside Claude Code as a sub-agent:
[`.claude/agents/claude-review.md`](https://github.com/claude-builders-bounty/claude-builders-bounty/blob/opire/bounty-4-claude-review/.claude/agents/claude-review.md).
It mirrors the CLI behaviour (same output contract, same validation rules,
same untrusted-data separation).

## Examples

Real reviews generated by this tool on real open pull requests are in
[`examples/`](examples/):

- `examples/expressjs-express-pr-7626-review.md` - review of
  [expressjs/express#7626](https://github.com/expressjs/express/pull/7626)
- `examples/psf-requests-pr-7513-review.md` - review of
  [psf/requests#7513](https://github.com/psf/requests/pull/7513)

Both were produced with `--backend claude` (Claude Code CLI) on 2026-12-14.
See [`examples/README.md`](examples/README.md) for the exact commands.
