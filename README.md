<<<<<<< HEAD
# changelog.sh

Generate a structured `CHANGELOG.md` from your git history. Zero dependencies, pure bash.

## Features

- **Conventional Commits** — Parses `feat:`, `fix:`, `refactor:`, etc. automatically
- **Scopes** — Preserves `(scope)` from commit messages
- **Breaking Changes** — Detects `BREAKING CHANGE` in body or `!` in subject
- **GitHub Links** — Links each entry to the commit on GitHub
- **Prepend Mode** — Run repeatedly; new versions prepend to existing `CHANGELOG.md`
- **Dry-run** — Preview before writing with `--dry-run`

## Install

```bash
# Option 1: Clone and run directly
git clone https://github.com/yourname/changelog-generator
cd changelog-generator
./changelog.sh

# Option 2: Copy the script to your project
curl -o changelog.sh https://raw.githubusercontent.com/yourname/changelog-generator/main/changelog.sh
chmod +x changelog.sh
./changelog.sh
```

## Usage

```bash
# Generate from latest tag (default)
./changelog.sh

# Generate from specific tag
./changelog.sh --since v2.0.0

# Preview without writing
./changelog.sh --dry-run

# Custom output file
./changelog.sh --output CHANGES.md

# Show help
./changelog.sh --help
```

## Commit Format

Works with [Conventional Commits](https://www.conventionalcommits.org/):

| Prefix | Section |
|--------|---------|
| `feat:` | Added |
| `fix:` | Fixed |
| `perf:`, `refactor:`, `chore:`, `docs:`, `style:`, `test:`, `build:`, `ci:` | Changed (hidden if only these) |
| `revert:` | Removed |
| `BREAKING CHANGE:` in body or `!` in subject | Added (marked ⚠️ BREAKING) |

Examples:
```bash
feat(parser): add conventional commit parsing
fix: handle empty commit range
refactor: improve categorization logic
feat!: drop Node 12 support
```

## Requirements

- `bash` (3.2+)
- `git` (any recent version)

No external dependencies.

## License

MIT
=======
# Claude Builders Bounty

**Earn money building open-source tools for Claude Code.**

Claim a GitHub issue → build the tool → open a PR → get paid automatically on merge via Stripe.

🌐 **[claude-bounty-site.vercel.app](https://claude-bounty-site.vercel.app)**

---

## 💰 Open Bounties

| # | Task | Reward | Status |
|---|------|--------|--------|
| [#1](https://github.com/claude-builders-bounty/claude-builders-bounty/issues/1) | **CHANGELOG skill** — auto-generate CHANGELOG from git history using Claude Code | $50 | 🟢 Open |
| [#2](https://github.com/claude-builders-bounty/claude-builders-bounty/issues/2) | **CLAUDE.md template** — sensible defaults for Next.js + SQLite SaaS projects | $75 | 🟢 Open |
| [#3](https://github.com/claude-builders-bounty/claude-builders-bounty/issues/3) | **Destructive bash blocker hook** — prevent `rm -rf`, `DROP TABLE`, etc. before they run | $100 | 🟢 Open |
| [#4](https://github.com/claude-builders-bounty/claude-builders-bounty/issues/4) | **Claude Code PR review sub-agent** — reads open PRs and posts structured review comments | $150 | 🟢 Open |
| [#5](https://github.com/claude-builders-bounty/claude-builders-bounty/issues/5) | **n8n + Claude Code weekly dev summary** — automated workflow that generates and sends a weekly digest | $200 | 🟢 Open |

**Total pool: $575** — more bounties coming as these get claimed.

---

## 🚀 How it works

### For builders

1. **Browse issues** — each open issue is a paid task with a clear spec
2. **Claim it** — comment `/assign` on the issue to reserve it (one per person at a time)
3. **Fork & build** — implement the tool, skill, hook, or workflow described
4. **Open a PR** — include tests, a demo GIF or output, and a short description
5. **Get paid** — payment is sent automatically via [Opire](https://opire.dev) + Stripe once your PR is merged

No invoices. No waiting. Payment on merge.

### For sponsors

Want to add a bounty? [Open an issue](https://github.com/claude-builders-bounty/claude-builders-bounty/issues/new) with:
- A clear description of what you want built
- The reward amount you're offering
- Acceptance criteria

---

## 📦 What can be bounty-funded?

- **Skills** (`.claude/skills/`) — reusable workflows invoked by Claude Code
- **Hooks** (pre/post tool hooks) — validation, safety checks, formatting
- **CLAUDE.md templates** — project-specific context files
- **Sub-agents** — specialized agents for code review, testing, deployment
- **MCP integrations** — tools that connect Claude Code to external services
- **Automation workflows** — n8n, Make, Zapier workflows that integrate Claude Code

---

## 🛠 Stack

- **Payments**: [Opire](https://opire.dev) (bounty management) + Stripe
- **Issues**: GitHub Issues (bounty tracking)
- **Landing**: [claude-bounty-site.vercel.app](https://claude-bounty-site.vercel.app)

---

## 📬 Stay updated

- Twitter: [@ClaudeBounty](https://twitter.com/ClaudeBounty)
- GitHub Discussions: [Announcements](https://github.com/claude-builders-bounty/claude-builders-bounty/discussions)

---

*Built with Claude Code · Bounties paid via Opire + Stripe*
>>>>>>> 40525226d2a71cabde12fc94bc84b0befdbe592b
