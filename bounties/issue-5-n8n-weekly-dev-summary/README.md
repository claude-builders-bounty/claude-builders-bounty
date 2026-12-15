# Weekly dev summary for Discord

Every Friday at **17:00 UTC**, n8n collects seven days of GitHub activity, asks Claude for a short narrative in English or French, and posts it through a Discord webhook. The webhook determines the destination channel.

> **Choose a live model before running.** The export preserves `claude-sonnet-4-20250514` from [issue #5](https://github.com/claude-builders-bounty/claude-builders-bounty/issues/5). [Anthropic retired it on June 15, 2026](https://platform.claude.com/docs/en/about-claude/model-deprecations). Leaving this ID unchanged will fail on the live API when there is activity.

## Setup in five steps

1. **Import** [workflow.json](./workflow.json) using **Import from File** in the n8n editor. The schedule starts disabled. All nodes are built in.
2. **Configure** the **Configuration** node. Set `repository` to `owner/repo`, `language` to `EN` or `FR`, and `model` to a supported ID such as `claude-sonnet-4-6`. The default public repo is `cli/cli`. For private repos or higher rate limits, select the same GitHub API credential on **both** GitHub HTTP nodes using **Predefined Credential Type**. Grant read access to contents, issues and pull requests.
3. **Connect Claude** in **Claude Messages**. Create a **Header Auth** credential with name `x-api-key` and your Anthropic API key as its value.
4. **Connect Discord** in **Discord webhook**. Create a **Discord Webhook** credential using a URL copied from the target channel’s **Integrations → Webhooks** settings. Keep secrets in credentials.
5. **Execute workflow** manually in a test channel. Check the message and the execution log, then **Publish** the workflow to enable cron `0 17 * * 5`. Change the schedule in **Friday 17 UTC** if needed.

## What gets reported

- Each run uses the previous seven days up to the trigger minute, including the start and excluding the end. Commits use the default branch and committer timestamp. GitHub’s issues endpoint also returns PRs. The workflow checks `closed_at` on closed issues and `pull_request.merged_at` on PRs, excluding unmerged closures and deduplicating across pages.
- Each endpoint fetches up to 25 pages of 100 records. A remaining next page stops the run to avoid reporting partial totals. Increase **Max Pages** on the affected node if needed.
- n8n computes the counts. Claude receives the repo name, time window, totals and up to 40 examples per category, each with an identifier and up to 160 characters of the title or commit subject. Check that sharing these details with Anthropic and Discord is appropriate for your repo. GitHub responses may also appear in n8n execution history.
- A quiet week sends a localized note without calling Claude. An API error or unfinished narrative stops delivery. Check the failed node before retrying. Discord messages are split in order with mentions neutralized.
- The GitHub nodes do not auto-retry: on a rate-limit response (HTTP 403/429) or any API failure the run stops immediately instead of hammering GitHub. Re-run the workflow manually after the `X-RateLimit-Reset` window, ideally on a schedule that avoids the limit.
- The repository must contain at least one commit. An empty repository makes the commits endpoint answer HTTP 409 and the run stops before fetching issues and PRs.

## Example message

Illustrative English narrative for a fictional repo, written by hand.

```text
**Weekly summary · demo/exporter**
2026-03-06 17:00 → 2026-03-13 17:00 UTC
Commits · 8   |   Closed issues · 2   |   Merged PRs · 2

The team focused on making CSV exports reliable for international customers.
Names with accents now survive a round trip, and dates keep their original time zone.

- PR #42 adds UTF-8 round-trip tests for the names reported in #38.
- PR #45 preserves offsets when exporting timestamps, covering the case in #41.
```

## Execution evidence

Imported the supplied JSON using the **n8n 2.50.11** CLI. The screenshot shows manual execution **#6** of a test copy on that local instance. GitHub was live (`cli/cli`, 26 commits, 29 closed issues, 9 merged PRs). The test copy used a local Messages API stub and a local Discord webhook receiver with test credentials. The stub checked the requested model and headers. Its reply is labeled in the captured output. No live Anthropic generation or Discord post was performed.

![Successful n8n execution with the mock webhook receipt in the output panel](./execution.png)

Additional local n8n runs exercised two pages per endpoint, a quiet French week, and a simulated Claude 404 with no delivery. For offline regression checks, run `node --test workflow.test.cjs` in this directory with Node.js 20 or newer. These checks exercise the exported graph and Code nodes without API keys.
