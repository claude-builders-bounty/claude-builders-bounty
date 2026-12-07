# pr-reviewer

A Claude Code sub-agent + CLI + GitHub Action that reviews any pull request
and posts ONE structured Markdown comment:

```markdown
## Summary of changes        ← 2–3 sentences: what the PR does and why
## Identified risks          ← bullet list: concrete failure modes, most severe first
## Improvement suggestions   ← bullet list: actionable, most valuable first
## Confidence score: Low | Medium | High   ← rubric in agents/pr-reviewer.md
```

The review instructions live in [`agents/pr-reviewer.md`](agents/pr-reviewer.md)
(a `.claude/agents`-format sub-agent definition). Both the CLI and the Action
send that file as the system prompt, so the sub-agent and the tooling can
never drift apart.

## Layout

| Path | What it is |
|---|---|
| `agents/pr-reviewer.md` | The sub-agent definition (frontmatter + review contract) |
| `claude-review` | The CLI (Python 3, stdlib only — no pip installs) |
| `.github/workflows/pr-review.yml` | GitHub Action: reviews every PR and posts/updates the comment |
| `examples/` | Two real-PR review outputs (see provenance note below) |
| `test.sh` | Self-checks: frontmatter, `--help`, workflow YAML, example blocks, live CLI run |

## Setup

Nothing to install for the deterministic path: `claude-review` is one
executable Python 3 file (stdlib only) and needs `curl` for GitHub API
access. For LLM-backed reviews, provide **one** of:

| Backend | Enabled by | Notes |
|---|---|---|
| `claude` | `claude` CLI on `PATH` | Headless Claude Code; best fidelity |
| `anthropic` | `ANTHROPIC_API_KEY` | Anthropic Messages API via curl |
| `openai` | `OPENAI_API_KEY` | Any OpenAI-compatible `/chat/completions` (set `OPENAI_BASE_URL` / `OPENAI_MODEL` for self-hosted) |
| `heuristic` | always | Deterministic diff analysis, no network, no key — the fallback that keeps the Action green without secrets |

`--backend auto` (the default) picks the first available in that order.
Override the model with `--model NAME` or `CLAUDE_REVIEW_MODEL`.

Optional: a GitHub token (`GITHUB_TOKEN` / `GH_TOKEN` / `gh auth token`)
lifts API rate limits and is required for `--post`.

## Usage — CLI

```bash
# Review a PR by URL, owner/repo#N, or bare number + --repo
./claude-review --pr https://github.com/psf/requests/pull/6667
./claude-review --pr pallets/click#39
./claude-review --pr 123 --repo owner/repo

# Review a local diff (file or stdin)
./claude-review --diff-file changes.diff --title "My change"
cat changes.diff | ./claude-review --diff-file - --title "My change"

# Force a backend / write to a file / post as PR comment
./claude-review --pr owner/repo#1 --backend heuristic --output review.md
./claude-review --pr owner/repo#1 --post    # idempotent: updates the previous comment
```

Useful flags: `--backend`, `--model`, `--max-diff-lines` (default 4000),
`--max-tokens`, `--print-prompt` (inspect the assembled prompt),
`--save-context PATH` (cache fetched PR JSON), `--no-gh`, `--agent-file`.
Full help: `./claude-review --help`. Exit codes: `0` ok, `1` runtime
error, `2` bad usage.

## Usage — GitHub Action

Copy `.github/workflows/pr-review.yml` into your repo (adjusting the
`python3 pr-reviewer/claude-review ...` path if you vendor the script
elsewhere) and it will:

1. run on `pull_request` (opened / synchronize / reopened) and via
   `workflow_dispatch` (input: PR number),
2. fetch the PR metadata + diff,
3. run the review,
4. post it as a PR comment — or **update** the existing review comment
   (matched by an HTML marker) on subsequent pushes, so PRs don't fill up
   with stale reviews.

Secrets: `ANTHROPIC_API_KEY` and/or `OPENAI_API_KEY` are optional — without
them the review falls back to the deterministic heuristic backend, so the
Action never fails for want of a key. `GITHUB_TOKEN` is provided
automatically. Set `CLAUDE_REVIEW_MODEL` as a repo variable to pin a model.

## The four output blocks (contract)

Every review — from any backend — contains exactly these four `##`
headings, in this order (validated by the CLI and by `test.sh`):

1. **`## Summary of changes`** — 2–3 plain-language sentences: what the PR
   does and why; mentions the shape of the change when it matters.
2. **`## Identified risks`** — bullet list of concrete failure modes, edge
   cases, or maintenance hazards, each pointing at something in the diff;
   `None identified.` when genuinely clean.
3. **`## Improvement suggestions`** — bullet list, most valuable first;
   the first bullet is what you'd ask for before approving.
4. **`## Confidence score: Low | Medium | High`** — the score goes *in* the
   heading. Rubric: **High** = small, self-contained, tested, no risky
   patterns; **Medium** = the normal case (moderate size, partial tests,
   thin description); **Low** = large/truncated diff, no tests alongside
   source, or contradictory signals.

## Examples

Two real-PR review outputs live in [`examples/`](examples/):

- [`examples/psf-requests-6667.md`](examples/psf-requests-6667.md) —
  psf/requests#6667, "Avoid reloading root certificates to improve
  concurrent performance" (1 file, +28/−18) → Confidence: Medium
- [`examples/pallets-click-39.md`](examples/pallets-click-39.md) —
  pallets/click#39, "A couple drive-by edits to the Python 2/3 docs"
  (1 file, +6/−6) → Confidence: High

**Provenance note:** the PR metadata and full diffs were fetched live from
the GitHub API; the reviews themselves were hand-written by the finishing
agent (Hermes) against the exact contract in `agents/pr-reviewer.md`,
because neither the `claude` CLI nor an `ANTHROPIC_API_KEY` was available
in the build environment. The CLI itself is exercised end-to-end (fetch →
agent load → review → contract validation) by `test.sh` via its heuristic
backend, and the same fetch path feeds the LLM backends unchanged.

## Tests

```bash
./test.sh
```

Checks: (1) agent frontmatter parses with `name` + `description`,
(2) `claude-review --help` exits 0, (3) the Action YAML parses
structurally, (4) both example outputs contain all four required blocks,
(5) a live end-to-end CLI run on a real PR (skipped, not failed, if the
network is down).