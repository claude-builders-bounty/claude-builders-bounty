# Weekly GitHub summary with Claude and email

Import `weekly-github-summary.json` into n8n. Every Friday at **17:00 Europe/Paris**, it reads the past week's GitHub activity, asks Claude for an English or French narrative, and sends a plain-text email through SMTP. A Manual Test trigger is included.

**Current model blocker:** the bounty requires `claude-sonnet-4-20250514`. Anthropic lists this model as retired on **June 15, 2026**. The export preserves that exact default rather than silently changing the requirement. It cannot complete a real Claude call with the retired model. Get the bounty owner's approval for a supported replacement, then change `model` in Configure. See [Anthropic's model deprecations](https://platform.claude.com/docs/en/about-claude/model-deprecations).

## Setup — five steps

1. In **n8n 2.49.9**, import `weekly-github-summary.json` from a file. Keep it unpublished while setting it up. The JSON is standalone; no npm packages, custom nodes, or external code files are needed to run it.
2. Open **Configure** and set `owner`, `repo`, `fromEmail`, `toEmail`, and `language` (`EN` or `FR`). Use one plain email address per field. Set an approved, available Claude `model` as explained above. These settings contain no passwords or API keys.
3. In **Claude Narrative**, choose a **Header Auth** credential with name `x-api-key` and your Anthropic API key as its value. In **Send Summary Email**, choose an **SMTP** credential for your email provider, with TLS configured. Public GitHub reads need no credential. For private repositories or a higher rate limit, select a **GitHub API** credential in each of the three GitHub HTTP Request nodes; grant repository Contents, Issues, and Pull requests **read** permissions. Store all secrets in n8n credentials.
4. Run **Manual Test**. This makes API calls and sends one email to the configured recipient. Confirm **Check SMTP Acceptance** ends with `status: smtp_accepted`, then inspect the received email and its dates/counts. Each Claude call, including a retry, may be billed by your API provider. A failed step stops the workflow before later steps run.
5. Check **Workflow Settings → Timezone = Europe/Paris** and **Friday 17:00 → Cron = `0 0 17 * * 5`**. Change the timezone and update the node note if you need another zone; the report automatically uses the workflow timezone. Save and **publish** the workflow to enable its schedule.

## What the report includes

- Commits on the repository's **default branch**, filtered by the commit's **committer date**.
- Currently closed issues whose **`closed_at`** is in the reporting window. Entries with `pull_request` are excluded, so PRs are not counted as issues.
- Closed PRs whose **`merged_at`** is in the window. Closed but unmerged PRs and older merges that were merely updated this week are excluded.

The window starts one **calendar week** before execution in the workflow's timezone and ends at execution time. The start is included; the end is excluded. Calendar-week subtraction handles daylight-saving changes. Exact UTC dates and separate counts appear in the email. A merge can also create a commit or close an issue, so these counts are never added into a misleading total.

All three endpoints use `per_page=100` and numeric page pagination. Link headers indicate whether another page exists, but their URLs are never followed. Closed PRs are requested in descending update order; pagination may stop after a whole page older than the window. Update dates control pagination only; **merge dates control inclusion**. There is no GitHub Search API 1,000-result cap.

Commit messages and issue/PR titles are sent to Claude. Issue/PR bodies, patches, comments, and author emails are not needed for this digest and are not sent. Supplied links are built from the configured GitHub repository and validated item IDs, not from repository text.

## Failure handling and limits

GitHub and Claude HTTP nodes retry up to three times. HTTP errors, malformed data, incomplete pagination, changed duplicate records, empty Claude output, and incomplete Claude responses fail the execution. API failures are never treated as an empty week. SMTP has no automatic retry; retrying a run after uncertain SMTP acceptance can produce a duplicate email. The final step checks acceptance for the exact configured recipient. SMTP acceptance does not prove inbox delivery.

Each endpoint has a **100-page safety limit**. Reaching it before completion fails the run. The complete Claude request is limited to **120,000 UTF-8 bytes**, and generated text to **30,000 bytes**. Oversized activity fails before sending an incomplete report; records are not silently sampled or truncated. Busy repositories may need a reviewed batching design.

If all three counts are zero, the email uses a fixed, honest no-activity sentence in EN or FR. Claude must still return a valid completed response before the email can be sent. This prevents invented accomplishments for empty weeks.

Repository text is untrusted, JSON-encoded, and enclosed inside escaped prompt boundaries. The system prompt tells Claude to ignore embedded instructions. Repository text cannot change the API endpoints, credentials, recipient, or workflow actions. HTTP requests use the fixed official GitHub and Anthropic hosts, with redirects disabled. The workflow never prints API keys or reads them in a Code node. No credentials or pinned test data are included in the export. Saved successful/error execution data and saved manual executions are disabled by default for privacy; you can temporarily enable them while debugging in a trusted instance.

This is an activity snapshot, not a GitHub event archive: an issue reopened before the run is no longer a currently closed issue, and later edits can change what the API returns. The workflow does not backfill missed or failed weeks automatically and does not deduplicate separate runs.

## Validation

The unchanged export imported into a real **n8n 2.49.9** instance. A separate local test copy also executed successfully through a **mock Claude API and local SMTP sink**. That proves n8n execution, pagination, payload handling, and SMTP handoff; it does **not** prove live Claude inference or delivery to a real inbox. See the [actual live-Claude n8n success screenshot](evidence/n8n-live-claude-execution.png), [9-case execution review](evidence/integration-review.json), and [24 unit tests](evidence/unit-tests.tap). A separate [live GitHub API run](evidence/live-github-review.json) also succeeded; its Claude response and SMTP destination still used local test services. The separate fixture review includes deliberate failures, checked to stop without sending mail. An additional [live Claude test](evidence/live-claude-review.json) then passed using the available `claude-sonnet-5-5` model, live public GitHub data, and local SMTP. See the [native n8n screenshot](evidence/n8n-live-claude-execution.png) and [generated summary](evidence/live-claude-summary.txt). This was one generation request with automatic retries disabled, an 8,000-byte request cap and 600-token output cap; usage was 589 input tokens and 308 output tokens. This proves the real Claude request path with that replacement, while the owner still needs to accept the model change. A further [full end-to-end run](evidence/full-email-review.json) passed with live GitHub, live Sonnet 5.5 and authenticated Gmail SMTP over TLS. An independent Gmail API read confirmed the message was in INBOX, its Message-ID matched the SMTP result, and its complete normalized body matched the generated report. See the [full-run screenshot](evidence/n8n-full-email-execution.png) and [generated report](evidence/full-email-summary.txt). This additional run used 589 input and 373 output tokens. The private sender/recipient and credentials are not included in the export; only masked receipt evidence is published. The full run was manually triggered; the weekly schedule remains unpublished. No API key is included in this contribution.

Development checks use only Node's standard library:

```sh
npm run build
npm test
# Optional: compare parameters with an installed n8n-nodes-base package:
node verify-n8n-schema.mjs /absolute/path/to/node_modules/n8n-nodes-base
```

The tests cover exact time boundaries, merge-versus-update dates, issue/PR separation, pagination overflow and malformed pages, prompt boundaries and payload limits, EN/FR no-data handling, Claude failures/truncation, SMTP rejection, and the exported Code nodes themselves. `src/logic.mjs` and `build.mjs` are editable source; regenerate the export after changing them.

Sources: [GitHub commits API](https://docs.github.com/en/rest/commits/commits#list-commits), [issues API](https://docs.github.com/en/rest/issues/issues#list-repository-issues), [pull requests API](https://docs.github.com/en/rest/pulls/pulls#list-pull-requests), [n8n pagination](https://docs.n8n.io/code/cookbook/http-node/pagination/), [Schedule Trigger](https://docs.n8n.io/integrations/builtin/core-nodes/n8n-nodes-base.scheduletrigger/), [Send Email](https://docs.n8n.io/integrations/builtin/core-nodes/n8n-nodes-base.sendemail/), and [Anthropic Messages API](https://platform.claude.com/docs/en/api/messages).
