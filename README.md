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
| [#1](../../issues/1) | SKILL: Generate a CHANGELOG from git history | $50 | 🟢 Open |
| [#2](../../issues/2) | TEMPLATE: CLAUDE.md for a Next.js + SQLite project | $75 | 🟢 Open |
| [#3](../../issues/3) | HOOK: Block destructive bash commands in Claude Code | $100 | 🟢 Open |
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

*Started by the Claude builder community · March 2026 · MIT License*

## claude_review.py

Structured heuristic review of a PR diff (summary, risks, suggestions, confidence). No API key.

```bash
python3 claude_review.py --pr https://github.com/owner/repo/pull/123
python3 claude_review.py --pr owner/repo#123 --out review.md
```

Sample outputs: `samples/` (real PRs #5441 and #5443). As a GitHub Action, comment out the workflow at `.github/workflows/claude-review.yml` into your repo.

## weekly-digest.workflow.json

n8n workflow: weekly cron (Fri 17:00) → GitHub commits/merged PRs/closed issues → Claude API → Discord webhook. Language switch EN/FR in the `Config` node.

Setup (5 steps):
1. Import `weekly-digest.workflow.json` in n8n.
2. Open `Config` and set `repo`, `webhook` (Discord) and `lang` (EN/FR).
3. Add a Header Auth credential `x-api-key: <ANTHROPIC_KEY>` to the `Claude API` node (and optionally `anthropic-version: 2023-06-01`).
4. Add GitHub header auth to the three GitHub nodes if you hit rate limits.
5. Hit Execute once; then activate the workflow for the weekly schedule.

Proven run on a real n8n instance: `docs/execution.png` (five nodes green; the only red is the Claude key, absent in the sandbox). Workflow canvas: `docs/workflow.png`.
