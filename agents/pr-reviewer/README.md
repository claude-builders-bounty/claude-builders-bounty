# claude-review — PR review agent (CLI + sub-agent + GitHub Action)

Reviews a GitHub PR and returns a **structured Markdown review**:
Summary (2–3 sentences) · Identified Risks · Improvement Suggestions ·
Confidence (Low/Medium/High).

Three ways to use it, one output template:

| Mode | Entry point |
|---|---|
| CLI | `python claude_review.py --pr <PR_URL>` (stdlib only, `gh` optional) |
| Claude Code sub-agent | `.claude/agents/pr-reviewer.md` — copy into your project, ask Claude to "review PR <url>" |
| GitHub Action | `github-action/claude-review.yml` — copy to `.github/workflows/`, reviews every new PR |

## Setup & usage

```bash
# 1. (optional) export ANTHROPIC_API_KEY=... for LLM-mode reviews
# 2. review to stdout:
python claude_review.py --pr https://github.com/owner/repo/pull/123
# 3. post it as a PR comment:
python claude_review.py --pr https://github.com/owner/repo/pull/123 --post
```

- **LLM mode** (`ANTHROPIC_API_KEY` set): diff + description → Anthropic
  Messages API (`claude-sonnet-4-20250514`, override with `CLAUDE_MODEL`),
  diff truncated to 60k chars, output validated to contain all four
  required sections. Any API failure falls back to heuristic mode.
- **Heuristic mode** (no key, or `--no-llm`): deterministic offline scan —
  sensitive paths (auth/secrets, migrations, CI, lockfiles), missing tests
  on non-trivial diffs, oversized PRs, TODO/debug leftovers. Always labelled
  `Confidence: Low — heuristic`, never presented as an LLM review.
- **Posting** uses your `gh` login if present, else `GITHUB_TOKEN`. Public
  PRs can be read unauthenticated via the REST API.

## Tested

- `python -m unittest discover -s tests -v` — 9 tests (URL parsing, every
  heuristic rule, diff truncation, template guarantee), no network.
- Live runs against 2 real PRs — outputs in `sample-outputs/`:
  [`pr-5448-review.md`](sample-outputs/pr-5448-review.md) (hook PR) and
  [`pr-5449-review.md`](sample-outputs/pr-5449-review.md) (changelog-skill PR),
  both generated in heuristic mode (`--no-llm`), hence Confidence: Low.
