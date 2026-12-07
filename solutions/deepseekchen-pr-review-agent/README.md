# PR review agent with schema-validated output

`pr_review.py` turns a git diff into **one JSON object that a machine can trust**:
every answer is validated against [`schema/review.schema.json`](schema/review.schema.json),
and an invalid answer is retried once with the validator errors pasted back into
the prompt. If it still does not validate, the process exits `1` — it never
prints prose that a CI job would have to scrape.

## Make the command available

`pr_review.py` is plain Python 3.10+ with no third-party dependencies. Either
run it with `python3 pr_review.py …`, or use the bundled wrapper so the
`claude-review` command in the examples resolves:

```bash
# Windows (cmd / PowerShell), from this directory
claude-review.cmd --pr https://github.com/owner/repo/pull/123

# macOS / Linux
chmod +x claude-review && ./claude-review --pr https://github.com/owner/repo/pull/123
```

```bash
# review a real PR (public diff; GITHUB_TOKEN optional for private repos / rate limits)
claude-review --pr https://github.com/owner/repo/pull/123 --provider anthropic --format markdown

# review a local diff, machine-readable
git diff main...HEAD | python3 pr_review.py --provider stub
python3 pr_review.py --diff pr.diff --provider anthropic --model claude-sonnet-4-5 -o review.json
```

```json
{
  "verdict": "request_changes",
  "summary": "3 finding(s) across 1 changed file(s) (3 added line(s)). Worst: blocker in app.py:11 — eval() runs attacker-controlled code.",
  "findings": [
    {
      "severity": "blocker",
      "file": "app.py",
      "line": 11,
      "category": "security",
      "message": "eval() runs attacker-controlled code",
      "suggestion": "Use ast.literal_eval() or an explicit parser."
    }
  ]
}
```

## Markdown review comment (`--format markdown`)

```markdown
## AI review — ❌ Request changes

**PR:** [https://github.com/o/r/pull/12](https://github.com/o/r/pull/12) — Add retry to client

### Summary of changes

Adds a retry loop around the API client and covers it with one test. The loop
does not back off, which is a blocker on a rate-limited endpoint.

### Risks

- **blocker** — `app/client.py:88` (correctness): retry loop can spin forever on repeated 429

### Suggestions

- `app/client.py:90` — log the attempt number before sleeping
- `tests/test_client.py:14` — assert the retry count, not just the final value

### Confidence: **Low**

_3 finding(s); verdict `request_changes`._
```

`confidence()` is derived from the worst finding — blocker → Low, major →
Medium, otherwise High — instead of asking the model how sure it feels.

## Why the schema is the point

An LLM review is only useful in CI if the consumer can rely on the shape:

- `verdict` is one of three values, and `enforce_verdict()` rewrites `approve`
  to `request_changes` when a blocker/major finding exists — a model that
  contradicts itself cannot slip through.
- `line` is always the **new** file number, so comments can be posted inline.
- `category` is a closed set, so findings can be routed (security → security
  channel, style → author only).
- `additionalProperties: false` at every level: no invented keys, no drift.
- At most 50 findings: a review is bounded work, not a firehose.

## Providers

| provider | needs | use |
| --- | --- | --- |
| `stub` (default) | nothing | deterministic heuristic review; powers the tests and works offline |
| `anthropic` | `ANTHROPIC_API_KEY` | real review via `api.anthropic.com`, stdlib `urllib` only |

The stub is not a toy: it catches `eval`, `exec`, `shell=True`, hardcoded
credentials, bare `except`, committed `.env` files, missing request timeouts,
and leftover `TODO`/`print`. It also proves the plumbing (diff parse → prompt →
JSON → schema) without a key or network.

## Real PRs reviewed

The CLI was run against public GitHub PRs (`--provider stub`, checked into
`samples/`):

- [pallets/itsdangerous#419](https://github.com/pallets/itsdangerous/pull/419) —
  reject non-ASCII input in `base64_decode` → 0 findings, `approve`
- [pallets/itsdangerous#418](https://github.com/pallets/itsdangerous/pull/418) —
  add `deserializer_kwargs` → 0 findings after the pytest-`assert` rule was
  narrowed, `approve`

With `--provider anthropic` and an `ANTHROPIC_API_KEY` the same command returns
the model's review instead of the heuristic one. One portability bug came out of
these runs: printing the ✅/⚠ badges to a cp936 console raised
`UnicodeEncodeError`, so the CLI now writes UTF-8 bytes to
`sys.stdout.buffer` and falls back to `sys.stdout` when there is no buffer.

## What is tested

`python3 -m unittest discover -s tests` — 38 tests, no network, no API key:

- diff parsing: new-file line numbers, removed lines skipped, deleted files,
  added lines whose text starts with `+++ `, hunk counters across two files;
- validator: missing/extra keys, bad enum, `line: 0`, short message, wrong type;
- JSON extraction: bare, fenced, embedded in prose, braces inside strings;
- the retry loop: invalid → valid succeeds after exactly two calls, invalid →
  invalid raises with the validator errors attached;
- rendering: confidence from the worst finding, risks/blockers kept out of
  `Suggestions`, missing suggestion text falls back to the message;
- the CLI exit codes (`0` valid, `1` invalid output, `2` bad input) including a
  missing schema file and a UTF-8-BOM schema (the Windows Notepad case).

## Exit codes

| code | meaning |
| --- | --- |
| 0 | review valid, written to stdout / `--output` |
| 1 | model output never validated (errors on stderr) |
| 2 | unreadable or empty diff, bad arguments |

## CI usage

Copy [`github/pr-review.yml`](github/pr-review.yml) to `.github/workflows/` and
add `ANTHROPIC_API_KEY` as a repository secret. It checks out, runs
`python pr_review.py --pr <html_url> --format markdown`, then posts the result
with `gh pr comment`.

Fork PRs get a read-only `GITHUB_TOKEN`, so the workflow only posts the comment
when the PR head is in the repository; for forks it uploads `review.md` as a
workflow artifact instead of failing the job.

## Limitations (stated, not hidden)

- The heuristic provider is regex-based: it is a baseline, not a senior reviewer.
- Large diffs are truncated to `--max-chars` (default 120k, head+tail kept);
  the CLI prints a warning with the original size to stderr, and very large PRs
  should be reviewed per directory.
- `anthropic` uses the Messages API with a plain prompt; no tool use, no caching.
- Line numbers point at added lines only — comments on unchanged context lines
  are out of scope.
