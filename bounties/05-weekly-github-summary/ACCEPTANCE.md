# Bounty #5 requirement check

Source: [original US$200 issue](https://github.com/claude-builders-bounty/claude-builders-bounty/issues/5), checked 2026-12-01.

| Requested result | Delivered evidence / remaining limit |
| --- | --- |
| Importable n8n JSON | `weekly-github-summary.json` imported unchanged into n8n 2.49.9. Uses built-in nodes only. |
| Weekly cron | Friday 17:00 in Europe/Paris, explicit workflow timezone. Manual trigger also provided. Schedule remains unpublished; no weekly automation has been activated for this delivery. |
| GitHub commits, closed issues, merged PRs for the week | Paginated API nodes and exact event-date filtering. Boundary and separation tests pass; live public GitHub reads also passed. |
| Claude API using `claude-sonnet-4-20250514` | The exact requested ID is preserved as the default. The API request is implemented, but this model retired on 2026-06-15 and a live test with the available replacement `claude-sonnet-5-5` passed (589 input tokens, 308 output tokens). A supported replacement requires the bounty owner's acceptance. |
| Email or Discord/Slack delivery | SMTP email chosen. Actual delivery to a local SMTP sink passed, including explicit rejection tests. A subsequent full run sent through Gmail SMTP over TLS; independent Gmail API verification confirmed INBOX receipt and matching Message-ID and body. |
| Configurable repository, destination, EN/FR | One Configure node holds these values. Both languages and changed workflow timezone passed actual n8n execution with fixtures. API key and SMTP password belong in the recipient's n8n credential store. |
| Real n8n test and success screenshot | Actual n8n 2.49.9 import and execution; `evidence/n8n-live-claude-execution.png`. HTTP fixtures simulated Claude and GitHub in the 9-case matrix; a separate run read live public GitHub data. The final screenshot and report show a successful real generation with `claude-sonnet-5-5` and local SMTP. |
| Setup instructions in five steps or fewer | README has five numbered setup steps. |

24 unit checks, the installed node-schema check, and 9 actual n8n runtime cases passed. The runtime cases include EN/FR success, an empty reporting week, GitHub HTTP failure, malformed GitHub metadata, Claude HTTP failure, empty Claude output, incomplete Claude output, and SMTP rejection. Failure cases stop without a mail or a success assertion.

## What the recipient supplies

The recipient creates their own **Header Auth** credential in the **Claude Narrative** node: header name `x-api-key`, value their Anthropic API key. They select their own **SMTP** credential in **Send Summary Email**. The imported JSON contains neither a key nor a password. A private GitHub repository also needs their read-only GitHub credential on the three GitHub request nodes.

The contributor supplied a private API key for authorized live generation tests; it is stored only in the local n8n credential store. No API purchase or public deployment was made. The contributor authorized a further real SMTP self-test; it was delivered to the same Gmail account and independently verified in INBOX. Submission status is recorded in the associated pull request. No recurring schedule was enabled. Delivery is a reviewable implementation with the limitations above, rather than proof that every bounty condition has been accepted or that US$200 will be paid.

## Model availability

[Anthropic's model retirement notice](https://platform.claude.com/docs/en/about-claude/model-deprecations) states that the exact requested Sonnet 4 model retired on June 15, 2026. The `model` setting is editable so the owner can approve and select an available Claude model. The live test proves API access and a completed summary with `claude-sonnet-5-5`; it does not establish maintainer acceptance of the model replacement or guarantee future provider availability.

## Evidence boundaries

The final screenshot is an unaltered capture of the actual n8n execution screen, labeled “PRIVATE TEST — live GitHub + live Claude + local SMTP.” It shows a completed generation and SMTP handoff. Its companion JSON records model, dates, token usage, and the source export hash. The test copy selects the supported model, binds local credentials, lowers token/input caps, disables automatic Claude retries and uses a local SMTP sink. Those changes are disclosed rather than presented as production-default behavior. No n8n database, login session, encryption key, API credential, or real recipient is packaged.

## Final full email run

`evidence/full-email-review.json` records the subsequent single n8n execution that read live GitHub, generated with live Sonnet 5.5 and sent via Gmail SMTP with TLS 1.3. Gmail API independently confirmed INBOX receipt, the same Message-ID, and the full report body. The public receipt masks the email address and hashes identifiers; raw mail headers, IP addresses, app passwords and tokens remain private. The unique self-test subject prefix and explanatory notice were test-only additions. The run was manually triggered; no recurring schedule was enabled.
