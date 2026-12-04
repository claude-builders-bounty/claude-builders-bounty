# Weekly GitHub development summary

An importable n8n workflow that emails a summary of GitHub's default-branch commits, closed issues, and merged pull requests from the previous seven days. It sends issue and pull request titles, commit subjects, identifiers, and links to Claude. Use a repository whose metadata you are authorized to share with the model provider.

## Setup

1. Import `weekly-dev-summary.json` into n8n. In **Configuration**, set the `owner/repository`, report language (`en` or `fr`), model, and sender and recipient addresses.
2. On the three **GitHub** nodes, select the same GitHub API credential, with read access to the selected repository. The reporting window is half-open, measured in UTC, and covers exactly seven days.
3. On **Draft with Claude**, select an HTTP Header Auth credential whose header name is `x-api-key` and whose value is your Anthropic API key. The default is `claude-sonnet-5-5`, the replacement Anthropic lists for the retired `claude-sonnet-4-20250514`.
4. Select your SMTP credential on **Send report email**. Run **Execute workflow** with a test recipient and confirm the email arrives.
5. The schedule is Friday at 17:00 UTC. Change it in **Every Friday** and **Workflow settings** if needed, then publish the workflow in n8n to enable the schedule.

The model receives exact counts and up to 40 examples in each category to bound the prompt. A failed HTTP request, a search response flagged as incomplete, or an incomplete Claude response stops the workflow before email delivery. GitHub Search caps a single query at 1,000 results. For bigger weekly windows, split the searches into smaller time ranges.

[GitHub REST API](https://docs.github.com/en/rest) · [Claude model deprecations](https://platform.claude.com/docs/en/about-claude/model-deprecations)

## Verification

The workflow was imported and executed successfully in n8n 2.31.4 using local test endpoints for GitHub, Anthropic, and SMTP. The test supplied two commit pages with one duplicate and one out-of-window commit, an empty closed-issues result, and one merged pull request. The Claude test endpoint checked the normalized counts and the SMTP sink received the resulting email. Live Anthropic execution and delivery to an external mailbox still need to be verified with production credentials. For a repeatable no-credential n8n run with local fixtures and a local mail capture (no external API calls or email delivery), see [`demo/README.md`](demo/README.md) and [`demo/sample-execution.json`](demo/sample-execution.json).
