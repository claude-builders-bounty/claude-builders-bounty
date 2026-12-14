# claude-review

AI code review for GitHub pull requests, from the CLI (or a GitHub Action).

`claude-review` takes a pull request URL, fetches the PR metadata and diff
from the GitHub REST API, builds a structured review prompt, and asks Claude
to produce a **structured Markdown review comment**:

```markdown
## Summary of changes
(2-3 sentences)

## Identified risks
- ...

## Improvement suggestions
- ...

**Confidence score:** Low | Medium | High
```

The output is validated before it is shown or posted: if the model misses a
required section, the tool automatically retries once with a corrective
instruction, and exits with a clear error if the output is still invalid.

Submission for [issue #4](../issues/4) (claude-builders-bounty).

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

## Setup

No installation step is required. From the repository root:

```sh
# Claude Code backend (default when `claude` is on PATH)
python claude-review/claude-review --pr https://github.com/owner/repo/pull/123

# Anthropic API backend
ANTHROPIC_API_KEY=sk-ant-... python claude-review/claude-review \
    --pr https://github.com/owner/repo/pull/123 --backend api
```

You can also make it directly executable and put it on your PATH:

```sh
chmod +x claude-review/claude-review          # macOS / Linux
cp claude-review/claude-review ~/.local/bin/claude-review
claude-review --pr https://github.com/owner/repo/pull/123
```

On Windows run it with `python claude-review\claude-review ...`.

## Usage

```
claude-review --pr URL [options]
```

Accepted PR reference formats:

- `https://github.com/owner/repo/pull/123`
- `owner/repo#123`
- `owner/repo/pull/123`
- `123` together with `--repo owner/repo`

### Options

| Option | Description |
|--------|-------------|
| `--pr URL` | Pull request to review (required). |
| `--repo owner/repo` | Repository to use when `--pr` is a bare number. |
| `--backend {auto,claude,api}` | Force the LLM backend (default: `auto` detection). |
| `--model MODEL` | Model for the API backend (default `claude-sonnet-4-5`) or for the Claude CLI. |
| `--dry-run` | Print the constructed prompt and exit; calls no LLM. Useful to inspect what the model will see. |
| `--post` | Post the review as a comment on the PR (needs `gh auth` or `GITHUB_TOKEN`). |
| `--header TEXT` | Header line prepended when posting with `--post`. |
| `--output PATH` | Also write the review to a file. |
| `--max-chars N` | Global diff budget in characters (default 150000). |
| `--per-file-chars N` | Per-file diff cap in characters (default 8000). |
| `--timeout SECONDS` | LLM call timeout (default 300). |

### Exit codes

| Code | Meaning |
|------|---------|
| 0 | Success |
| 2 | Usage error (bad PR reference, unwritable output file) |
| 3 | GitHub fetch error (network, 404, rate limit, posting failure) |
| 4 | LLM backend error (no backend available, timeout, empty response) |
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

## GitHub Action

A ready-to-use workflow lives at [`.github/workflows/claude-review.yml`](../.github/workflows/claude-review.yml).
It runs on every `pull_request` event, reviews the PR with the Anthropic API
backend and posts the result as a comment. To use it in your repository:

1. Copy the workflow into `.github/workflows/`.
2. Add an `ANTHROPIC_API_KEY` repository secret.
3. Make sure the workflow has `pull-requests: write` permission. Note that
   for PRs opened **from a fork**, GitHub issues a read-only token by
   default, so posting will fail unless you provide a write-capable token
   (the workflow is documented for this case).

The review step is `continue-on-error`, so a missing secret or a failed
review never blocks a pull request.

## Examples

Real reviews generated by this tool on real open pull requests are in
[`examples/`](examples/):

- `examples/expressjs-express-pr-7626-review.md` - review of
  [expressjs/express#7626](https://github.com/expressjs/express/pull/7626)
- `examples/psf-requests-pr-7513-review.md` - review of
  [psf/requests#7513](https://github.com/psf/requests/pull/7513)

Both were produced with `--backend claude` (Claude Code CLI) on 2026-12-14.
See [`examples/README.md`](examples/README.md) for the exact commands.

