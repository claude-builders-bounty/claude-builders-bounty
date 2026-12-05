# Claude Code PR Review Agent

A CLI tool that fetches a GitHub PR, analyzes its diff heuristically, and emits
a structured Markdown review comment.

## Setup (3 steps)

1. Install Python 3.11+ (stdlib only — no dependencies).
2. (Optional) Set `GITHUB_TOKEN` for higher rate limits / private PRs.
3. Run:

```bash
python claude_review.py --pr https://github.com/owner/repo/pull/123
```

## Usage

```bash
# Print review to stdout
python claude_review.py --pr https://github.com/owner/repo/pull/123

# Write review to a file
python claude_review.py --pr https://github.com/owner/repo/pull/123 --out review.md
```

## Output

Structured Markdown with: Summary, Risks, Suggestions, Confidence (Low/Medium/High),
and Files changed. See `sample-output-1.md` and `sample-output-2.md`.

## GitHub Action (optional)

See `.github/workflows/pr-review.yml` (not included by default; CLI is sufficient).
```