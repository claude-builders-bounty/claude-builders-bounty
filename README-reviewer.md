# claude-review — structured PR reviewer (Claude Code agent)

A self-contained agent that takes a PR URL, fetches its diff via the GitHub
API, analyzes it, and emits a **structured Markdown review comment**:

- **Summary of changes** (2–3 sentences)
- **Identified risks** (list)
- **Improvement suggestions** (list)
- **Confidence score**: Low / Medium / High

Works as a **CLI** and as a **GitHub Action** (workflow YAML included).

## CLI usage

```bash
python3 claude-review.py --pr https://github.com/owner/repo/pull/123
```

No API key needed for **public** repos. (For private repos, set
`GITHUB_TOKEN` and the script sends it as `Authorization`.)

Output goes to stdout — pipe it to a comment, a file, or an LLM.

## Example output (real runs, 2 PRs)

### `ggml-org/llama.cpp#33619` (small fix)
```markdown
## 🤖 Claude Code PR Review

**PR:** [ggml-org/llama.cpp#33619](https://github.com/ggml-org/llama.cpp/pull/33619) — ui: fix build OOM in eslint…

### Summary of changes
This PR … changes 1 file(s) (+0/-6). …

### Identified risks
- No high-severity issues detected by static heuristics (review logic manually).

### Improvement suggestions
- No specific improvements flagged — confirm tests cover the new behavior.

### Confidence score: **High**
```

### `vercel/next.js#102509` (large change)
```markdown
### Summary of changes
This PR … changes 14 file(s) (+2111/-23). …

### Identified risks
- Possible credentials/secrets in the diff — verify none are committed.

### Improvement suggestions
- Resolve or file the TODO/FIXME markers left in the diff.
- Remove debug `print`/`console.log` statements before merge.
- Test left in `.only`/`xit`/`xdescribe` (skipped) — re-enable before merge.
- Large addition volume (+2111) — verify no generated code / lockfile bloat.

### Confidence score: **Low**
```

## What it checks (heuristics)

`eval`/`exec` (injection), secrets/credentials in the diff, insecure `http://`,
empty `catch`/`except`, hard-coded passwords, `TODO`/`FIXME`, leftover debug
`print`/`console.log`, skipped tests (`.only`/`xit`/`xdescribe`), and
change-size heuristics. Confidence scales with diff size, file count, and the
presence of tests.

> The heuristic layer is **deterministic and testable**. To add real LLM
> judgment, wrap the same `analyze()` output and feed it to a Claude API call —
> the structured output contract stays identical.

## GitHub Action

See [`review.yml`](./review.yml) — drops into `.github/workflows/` and posts the
review as a PR comment automatically on every pull request.

## Requirements

Python 3.8+ (standard library only — no dependencies).
