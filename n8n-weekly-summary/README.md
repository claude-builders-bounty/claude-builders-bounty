# Weekly Dev Summary — n8n + Claude

An n8n workflow that generates a weekly narrative summary of a GitHub repo's
activity using the Claude API, delivered via Discord/Slack webhook.

## Setup (5 steps)

1. Import `weekly-dev-summary.json` into n8n (Workflows → Import).
2. Set variables in the "Config Variables" node: `repo` (owner/repo), `githubToken`,
   `claudeKey`, `webhookUrl`, `language` (EN/FR).
3. Activate the workflow.
4. (Optional) Adjust the cron in "Weekly Cron" (default: Friday 5pm).
5. Run once manually to verify.

## License

MIT
