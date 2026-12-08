# claude-review — structured PR reviews with Claude

A small, dependency-free CLI that takes a GitHub PR URL, fetches the diff, asks Claude
for a review, and prints a fixed Markdown structure:

- **Summary of changes** (2–3 sentences)
- **Identified risks** (tagged high / medium / low)
- **Improvement suggestions**
- **Confidence score** (Low / Medium / High)

Ships with a **GitHub Action** and a **Claude Code sub-agent**, and includes two real
sample reviews.

Solves bounty [#4](https://github.com/claude-builders-bounty/claude-builders-bounty/issues/4).

## Setup & usage (4 steps)

```bash
# 1. make it executable
chmod +x claude-review

# 2. export your keys
export ANTHROPIC_API_KEY=sk-ant-...
export GITHUB_TOKEN=ghp_...        # optional, recommended (rate limits + private repos)

# 3. review a PR
./claude-review --pr https://github.com/owner/repo/pull/123

# 4. (optional) write it to a file / post it
./claude-review --pr <url> --out review.md
```

No `pip install` — the script uses only the Python standard library (3.9+).

## Options

| Flag | Meaning |
|---|---|
| `--pr <url>` | GitHub PR URL (required) |
| `--out <file>` | Write the review to a file instead of stdout |
| `--model <id>` | Claude model (default `claude-sonnet-4-20250514`) |
| `--max-diff-chars <n>` | Truncate huge diffs (default 60,000) |
| `--token <t>` | GitHub token (default `$GITHUB_TOKEN`) |
| `--api-key <k>` | Anthropic key (default `$ANTHROPIC_API_KEY`) |
| `--dry-run` | Fetch the PR and print the prompt without calling Claude |

## GitHub Action

Copy `.github/workflows/claude-review.yml` into your repo, add `ANTHROPIC_API_KEY` as a
repository secret, and every new/updated PR gets a review comment automatically.

## Claude Code sub-agent

Copy `.claude/agents/pr-reviewer.md` into your project to get a `pr-reviewer` agent that
returns the same structured Markdown when asked to review a diff.

## Verified on real PRs

The fetcher was run against two live PRs in this repo:

- `claude-builders-bounty#5389` — 3 files, +264, 9,161 chars of diff
- `claude-builders-bounty#5390` — 2 files, +499, 16,476 chars of diff

Sample structured reviews are in [`samples/pr-5389.md`](./samples/pr-5389.md) and
[`samples/pr-5390.md`](./samples/pr-5390.md).

```bash
./claude-review --pr https://github.com/claude-builders-bounty/claude-builders-bounty/pull/5389 --dry-run
# Fetched claude-builders-bounty/claude-builders-bounty#5389: 9,161 chars of diff, 3 files.
```

## Files

- `claude-review` — the CLI (Python, stdlib only).
- `.github/workflows/claude-review.yml` — GitHub Action.
- `.claude/agents/pr-reviewer.md` — Claude Code sub-agent.
- `samples/` — real review outputs.
