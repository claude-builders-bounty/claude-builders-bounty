# claude-review

A PR reviewer agent: **diff in, structured Markdown review out.** Runs as a CLI or as a GitHub Action — same code path.

```
claude-review --pr https://github.com/owner/repo/pull/123
```

## Output shape (fixed, so it can be diffed and posted as-is)

```markdown
## PR review
**Target:** owner/repo#123
**Size:** 4 file(s), +219/-0

### Summary of changes
2–3 sentences.

### Risks
- **secret-shaped** — A string shaped like a credential is added to the diff.
  `+const token = "ghp_...";`

### Suggestions
- Add or keep a test that would fail without this change.

### Confidence: **Medium**
```

## Why the risks are not just the model's opinion

A deterministic pass runs first and finds the things a reviewer always wants to see:

| Rule | Fires on |
|---|---|
| `tests-deleted` | a `.test.`/`.spec.` file removed |
| `test-skipped` | `.skip(` / `.todo(` added |
| `swallowed-error` | empty `catch {}` |
| `new-network` | `fetch` / `axios` / `https.request` added |
| `secret-shaped` | `ghp_`, `sk-`, `AKIA` shaped strings |
| `process-exec` | `child_process`, `subprocess.`, `os.system` |
| `migration` | `ALTER TABLE`, `DROP COLUMN`, `NOT NULL DEFAULT` |
| `print-debug` | `console.log`, `print(` |

Those findings are handed to the model as **evidence**, not as a suggestion. The
model writes the prose; the rules decide what counts as a risk. That split is why
the same diff produces the same risk list twice in a row.

## Degrades instead of failing

No `ANTHROPIC_API_KEY`, a timeout, or a malformed model reply → the CLI still
prints a valid review built from the deterministic pass alone, with
`Confidence: Low` and a one-line note saying the model was unavailable.
A reviewer that dies on a flaky network is worse than one that says less.

## Install

```bash
npm i -g .            # or: node bin/claude-review.js --pr <url>
export ANTHROPIC_API_KEY=sk-ant-...   # optional; without it the review is deterministic-only
```

## GitHub Action

`.github/workflows/claude-review.yml` — one job, four steps: checkout, build the
diff with `gh pr diff`, run the CLI, post with `gh pr comment`. Needs
`ANTHROPIC_API_KEY` as a repository secret; `GITHUB_TOKEN` is automatic.

## Samples

`samples/` contains two real diffs run through the CLI:

- `pr60.diff` → `review-pr60.md` (a 4-file API feature, no risks matched)
- `pr5411.diff` → `review-pr5411.md` (a Python hook with a hard-coded test token)

Both were produced with **no API key**, which is exactly the degraded path — so
the samples show the floor, not the ceiling.

## Limits

- The rule set is a floor, not an oracle: it will miss a logic bug and it will
  occasionally flag a legitimate `console.log`. That is why the model's pass sits
  on top rather than being replaced by it.
- Diffs are truncated at 30 KB before going to the model.
- `--post` is a stub; posting is the workflow's job, so the CLI stays pure and
  testable.
