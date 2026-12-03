# claude-review

Claude Code sub-agent / CLI that reviews a GitHub PR diff and posts a **structured Markdown** comment. Read-only; no PR mutation; no secrets read or echoed.

## Output shape (always)

```markdown
### Summary
2–3 sentences.

### Identified risks
- ...

### Improvement suggestions
- ...

### Confidence score: Low|Medium|High
```

## Setup (Claude Code)

1. Copy `scripts/claude-review/claude_review.py` and `bin/claude-review`, or add `bin/` to `PATH`.
2. Requires `git`, `gh` (GitHub CLI, authenticated) for `--pr`; `gh auth login` once. `--diff` needs no network.
3. Optional: a `claude` CLI on `PATH`. When present, the diff is sent to Claude for the review; when absent (or it fails), a deterministic structured review is emitted so output shape is stable.

As a **Claude Code sub-agent**, register `bin/claude-review` as the tool command; Claude Code itself can also call `claude-review --pr <url>`.

## Usage

```bash
claude-review --pr https://github.com/owner/repo/pull/123
claude-review --diff changes.diff
```

- `--pr`: read-only `gh api repos/{owner}/{repo}/pulls/{n}` + `/files`; nothing is posted unless you pipe output.
- `--diff`: review a local unified diff; no network.
- Never prints tokens/secrets; it does not read or echo `GITHUB_TOKEN`.

## GitHub Action

`.github/workflows/claude-review.yml` runs on PRs, invokes the CLI, and upserts a single review comment. It needs `gh` token `GITHUB_TOKEN` (repo-scoped, provided by Actions) and `permissions: pull-requests: write, contents: read`. If a `claude` CLI + `ANTHROPIC_API_KEY` are configured it uses Claude; otherwise deterministic output. **No payout/fund behavior.**

See `scripts/claude-review/claude_review.py`. Standard library only.
