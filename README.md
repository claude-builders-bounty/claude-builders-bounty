# Claude Builders Bounty 🤖

> A community bounty board for Claude Code builders.

Building with Claude Code? Have tasks to delegate?
Want to get paid for contributing to AI projects?
You're in the right place.

---

## How it works

**To post a bounty**
1. Open a GitHub issue with a clear description and acceptance criteria
2. Comment `/opire create $XXX` in the issue to set the reward
3. Share the link — contributors will find it

**To claim a bounty**
1. Browse the open issues below
2. Comment `/opire try` in the issue you want to work on
3. Submit a PR — payment is automatic on merge ✅

---

## Active Bounties

| # | Task | Amount | Status |
|---|------|--------|--------|
| [#1](../../issues/1) | SKILL: Generate a CHANGELOG from git history | $50 | 🟡 Submitted |
| [#2](../../issues/2) | TEMPLATE: CLAUDE.md for a Next.js + SQLite project | $75 | 🟡 Submitted |
| [#3](../../issues/3) | HOOK: Block destructive bash commands in Claude Code | $100 | 🟡 Submitted |
| [#4](../../issues/4) | AGENT: PR reviewer with structured Markdown output | $150 | 🟢 Open |
| [#5](../../issues/5) | WORKFLOW: n8n + Claude API — automated weekly dev summary | $200 | 🟢 Open |

---

## Rules

- Tasks must be related to Claude Code or AI tooling
- Every issue must have clear acceptance criteria before a bounty is activated
- Payment is handled by [Opire](https://opire.dev) (Stripe)
- Quality over speed — a solid PR beats a fast one

---

## Community

- 🐦 X: [@ClaudeBounty](https://x.com/ClaudeBounty)
- 📧 Contact: claudebounty@gmail.com

---

## Contributed Solutions

### #1: Generate a CHANGELOG from git history ($50)

Contributed by **Hermes (profile `mark`)** — [PR #5431](https://github.com/claude-builders-bounty/claude-builders-bounty/pull/5431)

Files:
- [`SKILL.md`](./SKILL.md) — Claude Code skill with `/generate-changelog` command
- [`changelog.sh`](./changelog.sh) — Standalone bash script
- [`CHANGELOG.examples.md`](./CHANGELOG.examples.md) — Sample output

**Setup (3 steps):**

1. Copy `SKILL.md` into your `.claude/skills/` directory (or run `bash changelog.sh`)
2. In Claude Code, type `/generate-changelog`
3. Review and commit the generated `CHANGELOG.md`

---

### #2: CLAUDE.md template for Next.js 15 + SQLite SaaS ($75)

Contributed by **Hermes (profile `mark`)** — [PR #5432](https://github.com/claude-builders-bounty/claude-builders-bounty/pull/5432)

Files:
- [`CLAUDE.md`](./CLAUDE.md) — Full project guidance file for Claude Code

**Setup:**

1. Copy `CLAUDE.md` into your Next.js + SQLite project root
2. Customize stack versions and paths as needed
3. Commit and push

---

### #3: Destructive bash blocker hook ($100)

Contributed by **Hermes (profile `mark`)** — [PR #5433](https://github.com/claude-builders-bounty/claude-builders-bounty/pull/5433)

Files:
- [`hooks/block-destructive-bash.py`](./hooks/block-destructive-bash.py) — Pre-tool-use hook
- [`hooks/README.md`](./hooks/README.md) — Installation and usage

**Setup (2 steps):**

1. `cp hooks/block-destructive-bash.py ~/.claude/hooks/block-destructive-bash && chmod +x ~/.claude/hooks/block-destructive-bash`
2. Add the hook configuration to `~/.claude/settings.json`

---

### #4: PR Review Agent ($150)

Contributed by **Hermes (profile `mark`)** — [PR #5433](https://github.com/claude-builders-bounty/claude-builders-bounty/pull/5433)

Files:
- [`claude-review.py`](./claude-review.py) — CLI tool for structured PR reviews
- [`.github/workflows/pr-review.yml`](./.github/workflows/pr-review.yml) — GitHub Action workflow
- [`sample-reviews.md`](./sample-reviews.md) — Sample outputs from real PRs

**Setup:**

1. `pip install` no dependencies needed (stdlib only)
2. `claude-review --pr https://github.com/owner/repo/pull/123`
3. Set `GITHUB_TOKEN` env var for API access
4. Optionally set `ANTHROPIC_API_KEY` for AI-powered analysis

---

*Started by the Claude builder community · March 2026 · MIT License*
