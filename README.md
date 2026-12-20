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

## Generate a changelog

1. Copy `changelog.sh` into a Git repository with at least one commit. Use Bash, Git and Python 3.9+ with full history and tags available.
2. From that repository, run `bash changelog.sh`.
3. Review `CHANGELOG.md` in the repository root before committing it.

The script uses the closest reachable tag selected by `git describe --tags` (including lightweight tags). Without tags it reads the full history. It skips merge commits and groups subjects by their first word or Conventional Commit type. For example, `feat(cli):` goes under Added, `fix!:` under Fixed, and `remove:` under Removed. Other subjects go under Changed. Empty groups are omitted.

Reruns replace only the block between `<!-- changelog:start -->` and `<!-- changelog:end -->`. Keep handwritten notes outside that block. To preserve an existing Unreleased section, rename it before the first run. When cutting a release, move the finished entries outside the markers before regenerating.

Run `bash test-changelog.sh` alongside the generator to exercise it in a temporary Git repository.
