# Validation

Windows, Node.js 24.20.0, n8n 2.50.15.

The exported workflow ran in a disposable n8n instance. Claude and Slack used local HTTP fixtures, so no provider credentials or paid calls were involved. The screenshot records a successful fixture execution in the n8n editor.

| Test | Exit | Result |
|---|---:|---|
| Normal activity | 0 | One Claude request and one webhook delivery |
| Empty activity | 0 | Zero counts and one delivery |
| Pagination | 0 | 101 commits fetched over two pages |
| GitHub HTTP 503 | 1 | No Claude request or delivery |
| Live public GitHub API, nodejs/undici | 0 | 11 commits, 15 closed issues, 13 merged PRs |

The fixture suite ran with `node test-workflow.cjs`. The live GitHub check ran with `$env:MO71_LIVE_GITHUB='1'; node test-workflow.cjs` in PowerShell. The live check still mocked Claude and Slack. Actual Anthropic credentials, model availability and Slack webhook delivery require a configured live run.
