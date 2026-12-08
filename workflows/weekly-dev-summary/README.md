# Weekly GitHub Dev Summary — n8n + Claude

An importable n8n workflow that, every Friday at 17:00, pulls a repo's last 7 days of
commits, closed issues and merged PRs from the GitHub API, asks Claude for a short
narrative update, and posts it to a Discord (or Slack) webhook.

Solves bounty [#5](https://github.com/claude-builders-bounty/claude-builders-bounty/issues/5).

## What it does

1. **Weekly Cron** — fires Friday 17:00 (editable).
2. **⚙️ Config** — one place for `owner`, `repo`, `language` (`EN`/`FR`), `webhookUrl`, `claudeModel`.
3. **Compute Week** — works out the 7-day window.
4. **Commits / Closed Issues / Merged PRs** — three parallel GitHub API calls (no auth needed for public repos).
5. **Assemble** — filters out PRs from the issues list, keeps only PRs merged this week, and counts everything.
6. **Build Prompt** — builds a language-aware prompt (EN or FR).
7. **Claude API** — calls `claude-sonnet-4-20250514` with the real week's data.
8. **Parse Response** → **Send to Discord** — posts the summary.

## Setup (5 steps)

1. **Import**: in n8n go to *Workflows → ⋯ → Import from File* and choose `weekly-dev-summary.json`.
2. **Configure**: open the **⚙️ Config** node and set `owner`, `repo`, `language` (`EN` or `FR`) and your `webhookUrl`.
3. **API key**: set the `ANTHROPIC_API_KEY` environment variable on your n8n instance.
4. **(Optional) Schedule**: edit **Weekly Cron** if you don't want Friday 17:00 (`0 17 * * 5`).
5. **Test**: click *Execute Workflow* once, confirm the Discord message, then toggle the workflow **Active**.

## Notes

- **Discord**: create a channel webhook (Channel → Integrations → Webhooks) and paste the URL into `webhookUrl`.
- **Slack**: replace the last node's URL with your Slack incoming-webhook URL and change the JSON body to `{"text": ...}`.
- **Language**: set `language` to `FR` for French output; anything else defaults to English.
- **Long summaries**: Discord caps messages at 2,000 chars; the last node truncates at 1,900 and adds `…`.
- **Private repos / rate limits**: add a GitHub token as an `Authorization: Bearer <token>` header on the three GitHub nodes.
- **Validation**: the workflow JSON is valid and every node/connection reference resolves (checked with `json.tool` + a reference audit). A live run needs your `ANTHROPIC_API_KEY` and webhook, so the execution screenshot is the only environment-specific step.

## Files

- `weekly-dev-summary.json` — the importable n8n workflow.
