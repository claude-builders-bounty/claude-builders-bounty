# Claude Code PR Review Agent

A dependency-free Python CLI that fetches a GitHub PR diff and produces a structured Markdown review.

## Setup

No installation required. Python 3.8+ is sufficient.

```bash
python3 claude_review.py --pr https://github.com/owner/repo/pull/123
```

## Usage

```bash
# Print review to stdout
python3 claude_review.py --pr https://github.com/owner/repo/pull/123

# Save review to file
python3 claude_review.py --pr https://github.com/owner/repo/pull/123 --output review.md

# Dry run (fetch PR metadata only)
python3 claude_review.py --pr https://github.com/owner/repo/pull/123 --dry-run
```

## Output Format

- **Summary**: 2-3 sentences describing the PR
- **Identified Risks**: List of potential issues (security, quality, etc.)
- **Improvement Suggestions**: Actionable recommendations
- **Confidence Score**: Low / Medium / High

## GitHub Action

```yaml
name: Claude PR Review
on:
  pull_request:
    types: [opened, synchronize]
jobs:
  review:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: '3.x'
      - run: python3 claude_review.py --pr ${{ github.event.pull_request.html_url }} --output review.md
      - uses: actions/github-script@v7
        with:
          script: |
            const fs = require('fs');
            const review = fs.readFileSync('review.md', 'utf8');
            github.rest.issues.createComment({
              issue_number: context.issue.number,
              owner: context.repo.owner,
              repo: context.repo.repo,
              body: review
            });
```

## Testing

Tested on real GitHub PRs:
- claude-builders-bounty/claude-builders-bounty#5393 (7 files, +354 lines)
- claude-builders-bounty/claude-builders-bounty#5456 (open PR, +files)

## License

MIT