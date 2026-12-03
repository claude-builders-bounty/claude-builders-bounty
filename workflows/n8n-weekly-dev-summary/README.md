# Weekly Dev Summary — n8n + Claude API

An importable n8n workflow that runs every Friday at 5 PM, collects the last
7 days of GitHub activity (commits, closed issues, merged PRs), asks
`claude-sonnet-4-20250514` to write a narrative summary, and posts it to a
Discord channel via webhook.

## Workflow

```
Weekly Schedule (cron: 0 17 * * 5)
  → Compute Week Range            (Code: since/until = now − 7d)
  → GitHub - Commits              (GET /repos/{repo}/commits?since&until)
  → Collect Commits               (Code: collapse array → 1 item)
  → GitHub - Closed Issues        (GET /repos/{repo}/issues?state=closed)
  → Collect Issues                (Code: collapse array → 1 item)
  → GitHub - Closed PRs           (GET /repos/{repo}/pulls?state=closed)
  → Collect PRs                   (Code: collapse array → 1 item)
  → Build Claude Payload          (Code: normalize + filter to window)
  → Claude - Generate Summary     (POST api.anthropic.com/v1/messages)
  → Discord - Deliver Summary     (POST Discord webhook)
```

The `Collect *` Code nodes exist because n8n's HTTP node emits one item per
array element — without them every downstream node would execute once per
commit/issue/PR. Each collector returns a single item so each step runs
exactly once per execution.

## Setup (5 steps)

1. **Set environment variables** on your n8n instance (n8n → Settings →
   Variables, or real env vars with `N8N_BLOCK_ENV_ACCESS_IN_NODE=false`):

   | Variable | Description | Example |
   |---|---|---|
   | `GITHUB_REPO` | `owner/repo` to summarize | `myorg/myrepo` |
   | `GITHUB_TOKEN` | GitHub PAT with `repo` read scope | `ghp_...` |
   | `ANTHROPIC_API_KEY` | Anthropic API key | `sk-ant-...` |
   | `DISCORD_WEBHOOK_URL` | Discord channel webhook URL | `https://discord.com/api/webhooks/...` |
   | `WEEKLY_SUMMARY_LANGUAGE` | Summary language | `English` or `French` |

2. **Import the workflow**: n8n → Workflows → ⋯ → Import from File →
   select `n8n-workflow.json`.

3. **Activate** the workflow (toggle, top-right). The cron trigger is already
   Friday 17:00 — edit the Schedule node to change it.

4. **Test manually**: open the workflow → "Execute workflow". Verify the
   Discord channel received the summary and check each node's output tab
   for errors.

5. **Going to production**: use a fine-grained GitHub PAT scoped to the one
   repo. To deliver via email or Slack instead of Discord, see below.

## Delivery options

The workflow delivers via **Discord webhook** (chosen for zero-credential
simplicity). To switch:

- **Slack**: point the last node at your Slack incoming-webhook URL and use
  body `{"text": "..."}`.
- **Email**: replace the last node with n8n's `n8n-nodes-base.emailSend`
  (SMTP credentials); body =
  `{{ $('Claude - Generate Summary').item.json.content[0].text }}`.

## Configurable variables

- **Schedule**: cron in the `Weekly Schedule` node (default `0 17 * * 5`).
- **Lookback window**: `7 * 24 * 60 * 60 * 1000` in `Compute Week Range`.
- **Model**: `claude-sonnet-4-20250514` in the Claude node's JSON body.
- **Language**: `WEEKLY_SUMMARY_LANGUAGE` env var (`English` default;
  `French` produces a French summary).
- **Caps**: each list is limited to 50 items before hitting Claude.

## Files

- `n8n-workflow.json` — the importable workflow (n8n 1.x format)
- `test/validate-workflow.mjs` — dependency-free test that parses the
  workflow, verifies the node graph, and executes every Code node against
  fixture GitHub data

Run the tests: `node test/validate-workflow.mjs`

## Data-handling notes

- The `/issues` endpoint also returns pull requests; `Build Claude Payload`
  drops entries containing `pull_request` and keeps only issues whose
  `closed_at` falls inside the window.
- PRs come from `/pulls?state=closed` and are filtered on `merged_at`, so
  closed-but-unmerged PRs are excluded.
- Commits are filtered server-side via the `since`/`until` query params.
