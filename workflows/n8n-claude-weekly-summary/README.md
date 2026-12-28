# n8n + Claude — Automated Weekly Dev Summary

Every Monday at 9:00, this workflow pulls the last 7 days of commits from a
GitHub repo, asks Claude for a plain-language summary (Highlights / By the
numbers / Watch-outs), and posts it to Slack.

```
Schedule (Mon 9am) → GitHub commits API → Format commits
  → Claude Messages API → Format Slack message → Slack webhook
```

## Setup (5 steps)

1. **Import:** in n8n, open Workflows → Import from File and choose
   `workflow.json` from this folder.
2. **GitHub:** in the *Get Last Week Commits* node, replace `OWNER/REPO` in the
   URL with your repository and `YOUR_GITHUB_TOKEN` with a fine-grained PAT
   that has read-only Contents access (or swap the header for an n8n GitHub
   credential). For a public repo you can delete the Authorization header.
3. **Claude:** in the *Summarize With Claude* node, replace
   `YOUR_ANTHROPIC_API_KEY` with your Anthropic API key. Optionally change
   `claude-sonnet-4-5` to another model in the JSON body.
4. **Slack:** create an Incoming Webhook for your channel
   (api.slack.com/apps → Incoming Webhooks) and paste its URL into the
   *Post To Slack* node, replacing `YOUR/SLACK/WEBHOOK`. Prefer email? Replace
   this node with n8n's Send Email node and use `{{ $json.text }}` as the body.
5. **Test & activate:** click *Execute Workflow* once to verify the message
   lands in Slack, check the schedule/timezone in the trigger node
   (default: Mondays 09:00 Asia/Kolkata), then toggle the workflow **Active**.

## Customizing

- **Schedule:** edit the cron expression in *Every Monday 9am*
  (`0 9 * * 1` = Monday 09:00; `0 9 * * 5` = Friday).
- **Window:** change `7*24*3600*1000` in the `since` query parameter.
- **Tone/sections:** edit the `system` prompt in *Summarize With Claude*.
- **Multiple repos:** duplicate the GitHub + Format nodes and merge the
  `commitList` strings before the Claude node.

## Notes

- Secrets are placeholders in the exported JSON — never commit real tokens.
  For shared instances, move them into n8n credentials / environment variables
  (e.g. `{{ $env.ANTHROPIC_API_KEY }}`).
- Commit subjects/authors are sent to the Anthropic API; keep that in mind for
  private repositories.
- If there were no commits, Claude still posts a short "quiet week" summary.

## Sample output

> :memo: *Weekly Dev Summary*
>
> *Highlights*
> • Passkey login shipped for all users
> • Fixed 404 handling on unknown slugs; documented all env vars
>
> *By the numbers*
> 23 commits from 4 contributors
>
> *Watch-outs*
> • `users` table renamed to `accounts` — update local DBs before pulling
