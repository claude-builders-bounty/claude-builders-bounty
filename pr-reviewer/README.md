# PR Reviewer — Claude Code Agent

A CLI tool that generates a structured Markdown review for a GitHub PR.

## Usage

```bash
python3 claude_review.py --pr https://github.com/owner/repo/pull/123
python3 claude_review.py --pr https://github.com/owner/repo/pull/123 --out review.md
```

## Output

Structured Markdown with Summary, Identified risks, Improvement suggestions,
Confidence score, and Files changed.

## Install

```bash
pip install -r requirements.txt  # none required beyond Python 3 + gh CLI
```

Requires `gh` CLI authenticated.

## License

MIT
