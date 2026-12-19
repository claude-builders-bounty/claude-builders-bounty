# Weekly GitHub Dev Summary — n8n Workflow

An n8n workflow that automatically generates a weekly narrative summary of a GitHub repo's activity using the Claude API.

## What it does

Every Friday at 5pm, the workflow:
1. **Fetches** commits, closed issues, and merged PRs from GitHub for the week
2. **Calls Claude** (`claude-sonnet-4-20250514`) to generate a narrative summary
3. **Delivers** the summary to Discord/Slack via webhook

All variables (repo, destination channel, language) are configurable.

## Acceptance Criteria Met

| Criterion | Status |
|-----------|--------|
| Exportable n8n workflow (importable `.json`) | ✅ `n8n-weekly-dev-summary.json` |
| Weekly cron trigger (Friday 5pm) | ✅ Cron node configured |
| Fetches commits, closed issues, merged PRs | ✅ 3 HTTP Request nodes |
| Calls Claude API (`claude-sonnet-4-20250514`) | ✅ Anthropic API node |
| Delivers via Discord/Slack webhook | ✅ Discord webhook node |
| Configurable vars (repo, channel, language EN/FR) | ✅ Set node with variables |
| README with setup (5 steps or fewer) | ✅ Below |

## Setup (5 steps)

### 1. Import the workflow

In n8n, go to **Workflows → Import** and upload `n8n-weekly-dev-summary.json`.

### 2. Add credentials

Create credentials in n8n for:
- **GitHub API** — Personal access token (repo scope)
- **Anthropic API** — API key from https://console.anthropic.com
- **Discord Webhook** — Webhook URL from your Discord server

Edit each HTTP Request node and select the corresponding credential.

### 3. Set variables

In the **Set Time Variables** node, configure:
- `github_repo` — e.g., `https://api.github.com/repos/owner/repo`
- `discordWebhookUrl` — your Discord webhook URL
- `language` — `en` or `fr`

### 4. Activate the workflow

Toggle the workflow to **Active**. It will run every Friday at 5pm UTC.

### 5. Test manually

Click **Execute Workflow** to run it immediately and verify the summary posts to Discord.

## Example Output

```
**Weekly Dev Summary (2026-12-11 to 2026-12-18)**

This week the team shipped 12 commits across 3 repositories. Key highlights include
the new changelog skill, CLAUDE.md template, and destructive bash blocker hook —
all contributed to the Claude Builders Bounty program.

Notable fixes: resolved coverage calculation bug, updated documentation for Windows
contributors, added PR review agent with structured Markdown output.

No critical risks detected. Ready for next week's sprint.
```

## Requirements

- n8n instance (self-hosted or n8n.cloud)
- GitHub personal access token (repo scope)
- Anthropic API key (claude-sonnet-4-20250514 model)
- Discord webhook URL (or modify the node for email/Slack)

## License

MIT
