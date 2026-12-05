# claude-review

A Claude Code sub-agent that reviews a GitHub PR and returns a structured Markdown comment.

## Setup (3 steps)

1. Copy `claude-review` into your PATH and `chmod +x` it.
2. Run `./claude-review --pr https://github.com/owner/repo/pull/123`.
3. Read the structured Markdown output (Summary / Risks / Suggestions / Confidence).

## Requirements

- A Claude Code agent available at `/usr/local/bin/agent` (or set the `agent` command in the script).
