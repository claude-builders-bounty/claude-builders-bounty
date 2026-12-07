# Weekly dev summary — n8n workflow

An importable n8n workflow: every **Friday at 17:00** it pulls the last seven
days of merged PRs, commits and closed issues from GitHub, asks Claude for a
short narrative, and posts it to a **Slack incoming webhook**. The prompt
language label is selectable between English and French.

> **Tested on a live n8n instance.** n8n 2.8.4 (self-hosted) imported the
> workflow and executed it end to end: all 10 nodes ran, the three commits
> produced three items without fanning the next node out, and one Slack POST
> was made — `Succeeded in 856ms`. GitHub, Anthropic and Slack were served by
> a local HTTPS mock (no credentials), which is documented, with screenshots,
> in [`live-test/`](live-test/README.md).

```
Schedule 17:00 → Set window → Merged PRs → Commits → Closed issues
  → Digest → Prompt → Claude → Format for Slack → Post to Slack webhook
```

- `weekly-dev-summary.json` — the workflow (10 nodes, 9 connections).
- `validate_workflow.py` — **structural** checks only: unique ids/names,
  resolvable connections, trigger reachability, non-empty Code nodes, balanced
  `{{ }}` expressions. It parses the JSON file; it does not execute the
  workflow, so a green run does not prove the workflow works in n8n.
- `tests/` — unittest suite for the validator plus regressions for the
  specific runtime defects listed at the bottom of this README.

## Setup (5 steps)

### 1. Import

n8n → **Workflows → Import from file** → `weekly-dev-summary.json`.

### 2. Provide the environment variables

The workflow reads **`$env.*`**, i.e. the environment of the n8n *process*.
It does **not** read n8n **Variables** (that is a licensed/enterprise
feature on some plans and is not used here). Nothing secret is stored in the
JSON, and there are no credential placeholders to fill in.

| variable | required | value |
| --- | --- | --- |
| `GITHUB_REPO` | yes | `owner/name` |
| `GITHUB_TOKEN` | yes | fine-grained PAT with `contents:read`, `pull requests:read`, `issues:read` for the repo. Raises the limit from 60 to 5,000 requests/hour and is required for private repos. |
| `ANTHROPIC_API_KEY` | yes | `sk-ant-…` |
| `SLACK_WEBHOOK_URL` | yes | `https://hooks.slack.com/services/…` from Slack → *Incoming Webhooks* |
| `SUMMARY_LANGUAGE` | no | `en` (default) or `fr` |
| `ANTHROPIC_MODEL` | no | default `claude-sonnet-4-20250514` |
| `N8N_BLOCK_ENV_ACCESS_IN_NODE` | no | must **not** be `true`; `true` blocks `$env` in expressions and Code nodes. Default is `false`. |

Docker (the variables must be on the container, not in the workflow):

```bash
docker run -d --name n8n -p 5678:5678 \
  -e GITHUB_REPO=owner/name \
  -e GITHUB_TOKEN=ghp_xxx \
  -e ANTHROPIC_API_KEY=sk-ant-xxx \
  -e SLACK_WEBHOOK_URL=https://hooks.slack.com/services/xxx \
  -e SUMMARY_LANGUAGE=en \
  -e N8N_BLOCK_ENV_ACCESS_IN_NODE=false \
  -e GENERIC_TIMEZONE=Europe/Paris \
  -v n8n_data:/home/node/.n8n \
  docker.n8n.io/n8nio/n8n
```

npm / npx: export the same variables before starting n8n, or put them in a
`.env` file **in the directory n8n is started from** (n8n loads `.env` with
dotenv), then restart n8n. `N8N_BLOCK_ENV_ACCESS_IN_NODE=true` in `.env` will
break every `$env` expression, so leave it unset/false. Env changes need an
n8n restart.

### 3. Set the timezone

The schedule and `$now` use the **workflow timezone**. Open the workflow →
**Settings → Timezone** and pick your zone; otherwise the instance default
applies (self-hosted n8n defaults to `America/New_York`). For a host-wide
default set `GENERIC_TIMEZONE` (IANA name, e.g. `Asia/Shanghai`) and, if you
want the container/system clocks aligned, `TZ`; restart afterwards. The
workflow ships with no timezone pinned so it follows the instance setting.

### 4. Check the three GitHub nodes

`Merged PRs`, `Commits` and `Closed issues` send
`Authorization: Bearer {{ $env.GITHUB_TOKEN }}`. If the token is missing, the
first node fails with GitHub's 401 and the run stops before Claude — that is
the expected failure, not a silent skip.

### 5. Activate

Toggle the workflow **Active**. Use **Execute workflow** once first; with the
default clock that collects the seven days ending now, so a manual run works
even on a non-Friday.

## What each node does

| node | why it exists |
| --- | --- |
| Every Friday 17:00 | Schedule Trigger, weekly on day 5 at 17:00 (workflow timezone) |
| Set window | computes `since`/`until`/`repo`/`language` once; `$now` is the only clock |
| Merged PRs | GitHub search API: `repo:… is:pr is:merged merged:>=since`, 100 per page. `executeOnce`, `alwaysOutputData` |
| Commits | `/repos/…/commits?since=…`, 100 per page. `executeOnce`, `alwaysOutputData` |
| Closed issues | GitHub search API: `repo:… is:issue is:closed closed:>=since`. `executeOnce`, `alwaysOutputData` |
| Digest | Code: reads **all** items from the three fetches, flattens by response shape, caps payloads, counts contributors |
| Prompt | builds the instruction (English/French label) + `JSON.stringify(digest)` |
| Claude | `POST api.anthropic.com/v1/messages`, `model` from `ANTHROPIC_MODEL` or `claude-sonnet-4-20250514`, 1,500 tokens |
| Format for Slack | turns Claude's text + digest stats into Slack mrkdwn |
| Post to Slack webhook | `POST $env.SLACK_WEBHOOK_URL` with `{"text": <markdown>}` |

## Runtime behaviour worth knowing

- **HTTP array responses.** The commits endpoint returns a JSON array; n8n's
  HTTP Request node splits it into **one item per commit**. The two search
  endpoints return `{ "total_count": n, "items": [...] }` and are not split.
  `Digest` therefore does `$('Commits').all()` (plus the other two fetches) and
  flattens each item according to its shape instead of calling `.map()` on
  `.first().json`.
- **Quiet weeks.** `alwaysOutputData: true` on the three fetch nodes means a
  zero-commit week still produces one (empty) item, so `Digest`, Claude and the
  webhook all run and the message accurately says 0. `Digest` filters the empty
  item out.
- **No fan-out.** `executeOnce: true` on the three fetch nodes means one GitHub
  search call per run even though `Commits` may emit up to 100 items; without
  it, `Closed issues` would run once per commit and burn the rate limit.
- **Contributor identity.** Merged-PR authors are GitHub **logins**
  (`pr.author.login`); commit authors are git **names**
  (`commit.author.name`). The digest keeps `prAuthors` and `commitAuthors` in
  separate maps and the message shows two separate lists; it never merges the
  two namespaces into one count.
- **Language.** `SUMMARY_LANGUAGE` selects one of two hard-coded prompt labels
  ("English" / "French"). Any other value falls back to English; this is not a
  general translation/i18n layer.
- **`until`.** It labels the window in the message header; the GitHub queries
  are open-ended (`>=since`), so a run delayed by a few days can include newer
  activity than `until`.
- **Retries.** All five HTTP nodes (three GitHub, Claude, Slack) have
  `retryOnFail: true`, `maxTries: 3`, `waitBetweenTries: 5000`. That rides out
  a brief 5xx or 429. It does **not** bridge GitHub's hourly rate-limit window,
  and it does not fix authentication (401) or missing-repo (404) errors — those
  still fail after the third try.
- **Slack payload.** The webhook receives `{"text": "..."}` only: Slack mrkdwn,
  no Block Kit. A webhook retry can duplicate a message if Slack accepted the
  first request but the response was lost.

## Limits

- GitHub search caps at 100 results per page; a very busy week is truncated
  (`min(100, real)`), and there is no pagination.
- One repo per run. For several repos, duplicate the three fetch nodes and
  merge before `Digest`.
- `GITHUB_REPO`, `GITHUB_TOKEN`, `ANTHROPIC_API_KEY` and `SLACK_WEBHOOK_URL`
  must exist in the n8n process environment. n8n **Variables** are not read
  and are a licensed feature on some plans.
- The live run used a mock for GitHub, Anthropic and Slack (fixtures served
  over local HTTPS), so the upstream data and the real Slack rendering are
  unverified; the n8n wiring itself is not.
- `validate_workflow.py` is a structural linter, not an execution test.

## Security notes

- No token or key lives in the workflow JSON; everything is read from the
  process environment.
- Only read scopes are needed; the workflow never writes to GitHub.
- PR/issue titles and commit messages are sent to Anthropic — treat the repo
  as external data and get approval before pointing this at a private repo.
- Execution data can contain the digest, the prompt and the generated summary;
  restrict n8n access and prune executions if that matters to you.

## Verification

```bash
python3 validate_workflow.py weekly-dev-summary.json   # valid: 10 nodes, 9 links
python3 -m unittest discover -s tests -p 'test_*.py'  # 18 tests
```

`validate_workflow.py` checks the exported JSON's shape only (schema fields,
links, reachability, non-empty Code, balanced expressions). It does not import
or execute the workflow in n8n — that verification is still outstanding. The
tests additionally assert the runtime fixes: `Digest` uses `.all()` and
flattening (not `.first()`), the fetch nodes set
`executeOnce`/`alwaysOutputData`, delivery is a webhook `POST`, contributors are
not mixed, and the JSON contains no mojibake.
