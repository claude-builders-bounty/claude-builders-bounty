# claude-review

A read-only pull request reviewer for Python 3.10+ and an optional Claude Code second pass. No dependencies for local review.

1. From the checkout, run `cd review && chmod +x claude-review && export PATH="$PWD:$PATH"`.
2. Run `claude-review --pr https://github.com/claude-builders-bounty/claude-builders-bounty/pull/5426`. This retrieves a public unified diff through GitHub's REST API and prints a Markdown comment. Add `--diff change.diff` to use an already downloaded diff for the same URL.
3. For model review, install and authenticate Claude Code, then append `--claude`. This sends the diff and candidate findings to the model and can incur costs. Only use approved public data. The agent runs in a temporary directory with tools disabled. It returns a review for human inspection. Nothing is posted automatically.

The default deterministic pass tracks new-side line numbers, ignores removed lines for rule matching, and flags review questions rather than confirmed defects. Files identified as tests or docs are generally excluded from risk checks. The reviewer skips binary contents, rejects inputs over 2 MB and limits the model pass to 120,000 characters. GitHub rate limits can apply. The tool does not execute PR code. Inspect generated Markdown before publishing.

## Evidence

Run `python3 test_review.py -v` from this directory. Five tests cover parsing, line numbers, invalid inputs, mocked HTTP and Claude CLI contracts, and confidence fallback. Live Claude authentication was not tested.

The saved reports were generated using the default CLI with `--diff` on actual GitHub API diffs. They are reproducible snapshots, not model transcripts.

| Public pull request | Report |
| --- | --- |
| [Bounty board #5426](https://github.com/claude-builders-bounty/claude-builders-bounty/pull/5426) | [Markdown](samples/5426.md) |
| [AkongaLabs #22](https://github.com/AkongaLabs/OSS-bounties/pull/22) | [Markdown](samples/22.md) |
