# PR Reviewer Agent — Claude Code Sub-Agent for Structured PR Reviews

> Takes a GitHub PR URL, analyzes the diff, and outputs a structured Markdown review.

## Install (2 commands)

```bash
cp -r agents/pr-reviewer ~/.claude/agents/pr-reviewer
chmod +x ~/.claude/agents/pr-reviewer/review.sh
```

## Usage

```bash
# Via CLI
bash ~/.claude/agents/pr-reviewer/review.sh https://github.com/owner/repo/pull/123

# Output goes to stdout (pipe to file or gh comment)
```

## Output Format

```markdown
## PR Review: #123 — Brief title here

### Summary
2-3 sentence overview of what this PR changes.

### Risks
- **[Severity]** Description of risk

### Suggestions
- Suggestion description

### Confidence Score: Medium

### Stats
- Files changed: N
- Additions: +NNN
- Deletions: -NNN
```

## How It Works

1. Extracts owner/repo/PR number from URL
2. Fetches PR diff via `gh api`
3. Sends diff to Claude Code (or uses built-in analysis) for review
4. Outputs structured Markdown

## Requirements

- `gh` CLI (authenticated)
- `jq` for JSON processing
- Network access (GitHub API)
