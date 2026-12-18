# Weekly GitHub developer summary

This n8n workflow runs Fridays at 17:00 UTC and sends a weekly narrative to Slack. A manual trigger is included for testing. The workflow starts inactive.

## Setup

1. Import `weekly-summary.json` into n8n. In **Configure and window**, set the public GitHub `owner/repo` and `EN` or `FR`.
2. In **Claude narrative**, select an HTTP Header Auth credential with header `x-api-key` and your Anthropic API key. The workflow requests `claude-sonnet-4-20250514`.
3. In **Send Slack message**, replace the placeholder URL with your Slack incoming webhook URL for the desired channel. Treat the URL as a secret and do not export or commit the configured workflow.
4. Run **Manual test** and inspect the execution and Slack message. API calls may incur provider charges. GitHub searches use public unauthenticated access and are subject to rate limits.
5. Activate the workflow when satisfied. Change the workflow timezone or schedule if needed.

Credentials are selected in n8n and are absent from the export. The workflow searches commits, closed issues and merged PRs in the preceding seven days, then filters results to the exact UTC window. It fetches all available pages up to GitHub's 1,000-result search limit and fails explicitly for incomplete searches or larger result sets. The narrative receives at most 200 entries per category, with counts and sampling metadata. Claude or Slack failures stop delivery.

## Local verification

`build-workflow.cjs` regenerates the export with Node.js. `test-workflow.cjs` imports and runs a test copy through a disposable n8n CLI using local mock GitHub, Claude and Slack endpoints. Install n8n 2.50.15 with Node.js 24 and set `N8N_CLI` to its CLI JavaScript entry point. Run `node test-workflow.cjs`. The default path is for the development workspace.

The four fixture scenarios passed on n8n 2.50.15 and Node.js 24.20.0. The exported production JSON also imported successfully. The outage scenario correctly returned exit 1 without sending a message. See `validation.md` and `n8n-fixture-execution.png`.

The mock run does not verify live credentials, provider availability or real Slack delivery. A live Claude/Slack run requires valid credentials. Set `MO71_LIVE_GITHUB=1` to additionally test against the public GitHub API while keeping Claude and Slack mocked.
