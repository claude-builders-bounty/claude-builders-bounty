# Claude PR Reviewer Agent

A zero-dependency Node CLI (plus a ready-made GitHub Action) that reviews a
pull request with Claude and posts **one structured, updatable comment**:
Summary → 🔴 Blocking → 🟡 Should fix → 🔵 Nits → Verdict.

Re-running on new pushes edits the same comment (found via a hidden marker)
instead of spamming the PR.

## Quick start (GitHub Action)

1. Add `ANTHROPIC_API_KEY` to your repo secrets
   (Settings → Secrets and variables → Actions).
2. Copy `.github/workflows/claude-pr-review.yml` from this repo into yours.
3. Open or update a PR — the review comment appears automatically.

The workflow needs `pull-requests: write` permission (already set in the YAML)
and skips draft PRs and forks (secrets are unavailable to fork workflows).

## Quick start (CLI)

```bash
# Node >= 18, no install step
ANTHROPIC_API_KEY=sk-ant-... GITHUB_TOKEN=ghp_... \
  node agents/pr-reviewer/claude-review.mjs --repo owner/name --pr 123

# Print the comment instead of posting it
ANTHROPIC_API_KEY=sk-ant-... \
  node agents/pr-reviewer/claude-review.mjs --repo owner/name --pr 123 --dry-run
```

`GITHUB_TOKEN` needs pull-request read + issue-comment write on the target
repo (fine-grained PAT or the Actions `GITHUB_TOKEN`).

## Configuration

| Env / flag | Default | Meaning |
| --- | --- | --- |
| `ANTHROPIC_API_KEY` | — (required) | Anthropic API key |
| `GITHUB_TOKEN` | — | GitHub token (not needed for `--dry-run` on public repos) |
| `CLAUDE_MODEL` / `--model` | `claude-sonnet-4-5` | model to review with |
| `MAX_DIFF_CHARS` | `60000` | diff budget sent to the model |
| `--repo`, `--pr` | `GITHUB_REPOSITORY`, `PR_NUMBER` | target PR |
| `--dry-run` | off | print instead of posting |

## How it works

1. Fetches the PR and its changed files from the GitHub REST API (paginated).
2. Builds a diff, skipping binaries, lockfiles, and generated output, and
   truncating to `MAX_DIFF_CHARS` (omitted files are noted in the prompt).
3. Sends title, description, and diff to Claude with a strict review rubric:
   correctness/security first, cite file context, no invented code, fixed
   markdown structure with a verdict.
4. Posts the result as a comment, or updates the previous bot comment.

## Cost & safety notes

- One API call per run; cost scales with diff size (capped by `MAX_DIFF_CHARS`).
- The review is advisory — it never approves, merges, or blocks merging.
- PR title/body/diff are sent to the Anthropic API; do not enable on repos
  where that is not acceptable. Secrets in a diff would be sent too — keep
  secret scanning on.

## Sample output

See [`examples/sample-review.md`](./examples/sample-review.md).
