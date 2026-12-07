# Live n8n execution — evidence

| | |
|---|---|
| n8n | 2.8.4 (self-hosted, `npm i n8n`, Windows Server, Node 22.14.0) |
| Workflow | `../weekly-dev-summary.json` (10 nodes) imported as-is, plus one `Execute Workflow Trigger` so the run can be started from the CLI |
| Execution | **Succeeded** — n8n UI shows `Succeeded in 856ms`, execution ID #4 |
| Date | 2026-12-07 (Asia/Shanghai) |

The shipped JSON was imported with `n8n import:workflow` and executed with
`n8n execute`. The only test-only change is the extra `Execute Workflow Trigger`
(the shipped workflow has just the Friday schedule). Everything else — the
schedule, the HTTP nodes, the Code nodes, the Slack webhook call — is the real
n8n engine.

**External APIs were mocked.** A self-signed HTTPS server on `127.0.0.1`
serves fixtures for `api.github.com`, `api.anthropic.com` and `hooks.slack.com`
(hosts-file override + `NODE_TLS_REJECT_UNAUTHORIZED=0` for the test run).
This keeps the test reproducible without a GitHub account or an Anthropic key.
No real repository, Claude call or Slack workspace was used.

## Nodes executed (execution #4)

| Node | Runs | Items out |
|---|---|---|
| Execute Workflow Trigger | 1 | 1 |
| Set window | 1 | 1 |
| Merged PRs | 1 | 1 |
| Commits | 1 | 3 |
| Closed issues | 1 | 1 |
| Digest | 1 | 1 |
| Prompt | 1 | 1 |
| Claude | 1 | 1 |
| Format for Slack | 1 | 1 |
| Post to Slack webhook | 1 | 1 |

## Requests the run made

| Host | Method | Path |
|---|---|---|
| api.github.com | GET | `/search/issues` (merged PRs, `is:pr is:merged`) |
| api.github.com | GET | `/repos/demo/repo/commits` |
| api.github.com | GET | `/search/issues` (closed issues, `is:issue is:closed`) |
| api.anthropic.com | POST | `/v1/messages` |
| hooks.slack.com | POST | `/services/T000/B000/XXXX` |

Each endpoint was hit exactly once — `executeOnce` and `alwaysOutputData` do
what they claim, and the three commits produced three items without fanning the
next node out three times.

## Slack payload as posted

```text
*Weekly dev summary (2026-11-30 → 2026-12-07)*

This week the team merged the retry work on the API client and fixed the Safari login crash. One dependency bump also landed. Nothing is blocked; the retry path still lacks a metrics hook.

*Merged PRs (2)*
- #101 Add retry to API client — @alice
- #102 Fix login redirect — @bob

*Closed issues (1)*
- #77 Login page crashes on Safari

*Top PR authors (GitHub login)*
- alice: 1 merged PR(s)
- bob: 1 merged PR(s)

*Top commit authors (git name)*
- Alice: 2 commit(s)
- Bob: 1 commit(s)
```

## Two real bugs the live run caught

1. **`$env` is blocked by default in n8n 2.x.** The first run died at `Set window`
   with `access to env vars denied`; the instance needs
   `N8N_BLOCK_ENV_ACCESS_IN_NODE=false`. The README now says this explicitly
   instead of implying that plain env reads just work.
2. **Slack answers with the plain text `ok`, not JSON.** The first end-to-end run
   posted the message and then failed `Post to Slack webhook` with
   `Invalid JSON in response body`, retrying three times. The node now sets
   `responseFormat: "text"`; the rerun succeeded with exactly one POST.

## Honest limits

- GitHub and Anthropic responses are fixtures, not a real repo or a real Claude
  call; the point is the n8n wiring, not the upstream data.
- No real Slack workspace; the webhook target is the local mock.
- The run was headless from the CLI; the screenshots were taken from the same
  instance's UI afterwards.

Screenshots: `execution-success.png` (green execution, ID #4) and
`workflow-canvas.png` (the shipped 10-node workflow in the same instance).
