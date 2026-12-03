<!-- claude-review: https://github.com/claude-builders-bounty/claude-builders-bounty/pull/5350 -->
> **PR**: claude-builders-bounty/claude-builders-bounty#5350 — feat(hooks): add pre-tool-use destructive bash & SQL command blocker
> **Author**: @popzigo-droid

## Summary
This PR adds a zero-dependency Python `PreToolUse` hook
(`hooks/block-destructive-bash/block_destructive_bash.py`) that scans Bash
tool input for destructive patterns (`rm -rf`, `git push --force`, `DROP`,
`TRUNCATE`, unscoped `DELETE FROM`), logs blocked attempts to
`~/.claude/hooks/blocked.log`, and denies via exit code 2 plus a JSON
`permissionDecision` payload. A README documents a two-command install that
mutates `~/.claude/settings.json`.

## Identified Risks
- **False positive on multi-line `DELETE`**: `DELETE_STMT` captures only up to
  the first newline (`[^;\n]*`), so `DELETE FROM t\nWHERE id=1` is treated as
  unscoped and blocked even though a `WHERE` clause exists.
- **Regex bypasses**: `rm -r -f` (split flags), `rm --recursive --force` in
  reversed order, `find ... -delete`, `dd`, and `mkfs` are not covered —
  acceptable for a guardrail, but the README overstates coverage.
- **`--force-with-lease` is blocked**: safer than `--force` yet grouped with
  it; some teams will want it allowed.
- **Fragile settings.json mutation**: the README's inline Python assumes
  `hooks.PreToolUse` is a list and will crash or corrupt settings if the file
  contains an unexpected shape; there is no backup before `write_text`.
- **Dual signaling**: writing the JSON decision to stdout *and* exiting 2 may
  cause Claude Code to surface the block twice depending on hook version.
- **No tests**: nothing exercises `inspect_command` against benign commands
  like `rm file.txt` or `DELETE FROM t WHERE ...`.

## Improvement Suggestions
- Extend `DELETE_STMT` handling to look ahead across newlines (e.g. match to
  `;` or end-of-string) before deciding a `WHERE` is missing.
- Broaden the `rm` pattern to catch separated flags (`-r\s+-f`,
  `--recursive\s+--force` in either order) or normalize the command first.
- Document the `--force-with-lease` decision explicitly, or exempt it.
- Replace the one-liner settings edit with a small `install.sh` that backs up
  `settings.json` and validates the result with `python -m json.tool`.
- Add a `tests/` directory with payload fixtures asserting allow/deny for at
  least the five blocked classes plus near-miss commands.

## Confidence
Medium — the core logic is compact and mostly correct, but the newline edge
case in `DELETE` handling and the untested install path are real gaps for a
security-adjacent hook.
