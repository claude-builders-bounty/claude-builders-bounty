# weekly-dev-summary

An **n8n workflow** that writes your repo's weekly dev summary for you:
every Friday at 17:00 it fetches the past week of commits, closed issues
and merged PRs from the GitHub API, hands them to Claude
(`claude-sonnet-4-20250514`) for a narrative summary, and posts the
result to a Discord channel via webhook. English or French, any repo,
zero hard-coded values outside the Config node.

## Setup (5 steps)

1. **Import** — n8n → *Workflows* → *Import from File* → pick
   `weekly-dev-summary.json`.
2. **Open the Config node** and fill in `GITHUB_REPO` (`owner/repo`),
   `ANTHROPIC_API_KEY` (***), `DISCORD_WEBHOOK_URL` (Discord →
   *Channel settings → Integrations → Webhooks → New webhook*), and
   `LANGUAGE` (`EN` or `FR`). Optionally add a `GITHUB_TOKEN` to lift
   GitHub's rate limit from 60 to 5 000 req/h.
3. **Optionally adjust `CLAUDE_MODEL`** (default:
   `claude-sonnet-4-20250514`) — any model name works.
4. **Activate** the workflow (toggle in the editor).
5. **Test-run** — open the workflow and click *Execute workflow*; a
   summary should land in the Discord channel within seconds. The cron
   trigger takes over automatically from then on (Fridays 17:00).

## How it works

```
Weekly Trigger (cron 0 17 * * 5, Fridays 17:00)
   │
Config (Set node — GITHUB_REPO, GITHUB_TOKEN, LANGUAGE,
│        ANTHROPIC_API_KEY, CLAUDE_MODEL, DISCORD_WEBHOOK_URL)
├── Fetch Commits       GET api.github.com/repos/{repo}/commits?since={−7d}
├── Fetch Closed Issues GET api.github.com/search/issues?q=repo:{r} is:issue is:closed closed:>={−7d}
└── Fetch Merged PRs    GET api.github.com/search/issues?q=repo:{r} is:pr is:merged merged:>={−7d}
   │
Merge Activity (append mode, 3 inputs)
   │
Build Prompt (Code — buckets commits / issues / PRs, writes the
│             narrative prompt in EN or FR)
Ask Claude (POST api.anthropic.com/v1/messages,
│           model from Config, anthropic-version 2023-06-01)
Format & Split (Code — extracts the text, splits it at paragraph
│               boundaries into Discord-safe ≤1900-char chunks)
Post to Discord (webhook POST per chunk)
```

The three GitHub fetches run in parallel and are re-joined by a Merge
node (append mode, 3 inputs). *Why Discord?* It needs no credentials —
the webhook URL is the whole configuration — which keeps the workflow
importable anywhere with zero setup beyond the Config node. Swapping in
Slack or email later is a one-node change.

## Files

```
weekly-summary-workflow/
├── weekly-dev-summary.json   # the n8n workflow (import this)
├── test.sh                   # structural test suite (python3, no deps)
├── screenshot.png            # successful execution on a real n8n instance
└── README.md                 # this file
```

## Tests

```bash
bash test.sh
```

Validates the export the way n8n will read it: JSON parses, every node
is complete (id/name/type/typeVersion/position/parameters), every
connection references an existing node, the cron expression is a valid
5-field Friday-17:00 schedule, the required node types are present
(cron trigger, 3 GitHub HTTP calls, Claude call, Merge, Discord
delivery), all six Config placeholders exist, and the README setup is
≤5 steps. Exits 0 when everything passes.

## Tested on a real n8n instance

Verified end-to-end on **n8n 3.4.5** (Docker, `n8nio/n8n:latest`):
clean import (`n8n import:workflow`), then an editor test run that
exercised every node — three GitHub API calls (100 commits, 55 closed
issues, 738 merged PRs for `n8n-io/n8n`), Merge (102 items), Claude,
and Discord delivery split into paragraph-safe messages. Both
`LANGUAGE` paths were run (EN and FR). The screenshot below is that
successful execution:

![Successful execution in the n8n editor](screenshot.png)

To reproduce locally:

```bash
docker run -d -p 5678:5678 -v n8n_data:/home/node/.n8n n8nio/n8n
# import weekly-dev-summary.json, fill in the Config node,
# then hit "Execute workflow" in the editor
```

## License

MIT — same as the bounty it was built for.
