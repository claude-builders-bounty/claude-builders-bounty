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

## Generate a changelog

1. Copy `changelog.sh` to a full Git checkout with tags, Bash, Git 2.15+ and awk.
2. In the checkout run `bash changelog.sh`.
3. Review `CHANGELOG.md` before committing it.

The script groups non-merge commits since the nearest reachable tag into Added, Fixed, Changed and Removed. Without a reachable tag it reads all history up to HEAD. It recognizes conventional prefixes and common English verbs, falls back to Changed and omits empty sections. Review the groups for ambiguous commit subjects.

Rerunning replaces just the generated block. To opt in with an existing changelog, insert the following two lines where the Unreleased section should go. The script leaves unmarked files alone. Before tagging, move notes you wish to retain outside the markers and give them a release heading.

```markdown
<!-- changelog:start -->
<!-- changelog:end -->
```

Run `bash tests/changelog.sh` for the local tests. The [Flask example](examples/flask.md) shows the 57 non-merge commits from tag `3.1.3` to [49943b5a](https://github.com/pallets/flask/commit/49943b5a94413a530761350f04e896f76e8d620e). It was generated with eight-character commit abbreviations.

## Community

- 🐦 X: [@ClaudeBounty](https://x.com/ClaudeBounty)
- 📧 Contact: claudebounty@gmail.com

---

*Started by the Claude builder community · March 2026 · MIT License*
