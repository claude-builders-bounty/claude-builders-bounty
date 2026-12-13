# Block Dangerous Commands (Claude Code Hook)

A Claude Code `PreToolUse` hook for the `Bash` tool that intercepts dangerous
commands before they run, denies them with a clear explanation, and logs every
blocked attempt.

## What it blocks

| Pattern | Example |
|---|---|
| Recursive forced deletion | `rm -rf /`, `rm -fr build`, `rm -r -f x` |
| SQL `DROP TABLE` | `DROP TABLE users` |
| SQL `TRUNCATE` | `TRUNCATE TABLE orders` |
| `DELETE FROM` without `WHERE` | `DELETE FROM users` |
| Force push | `git push --force`, `git push -f` |

Safe commands (e.g. `ls -la`, `git push origin main`, `rm -r build`,
`DELETE FROM users WHERE id = 5`, `git push --force-with-lease`) pass through
untouched, so the normal permission flow still applies.

## Install (2 commands)

```bash
cp block-dangerous.sh ~/.claude/hooks/ && chmod +x ~/.claude/hooks/block-dangerous.sh
```

Then merge `settings-snippet.json` into `~/.claude/settings.json` (add the
`hooks` block; if you already have hooks, append the `PreToolUse` entry).

## How it works

- Claude Code pipes the hook input as JSON on stdin:
  `{"tool_input":{"command":"..."},"cwd":"...","hook_event_name":"PreToolUse"}`.
- On a dangerous match the hook prints:

```json
{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"deny","permissionDecisionReason":"..."}}
```

- Every blocked attempt is appended to `~/.claude/hooks/blocked.log`:

```
[2026-12-13T05:50:19Z] BLOCKED | project: /my/project | command: rm -rf /
```

- Dependencies: `bash`, `grep`, `sed`, `date` (all standard on macOS/Linux and
  Git Bash on Windows). If `jq` is installed it is used for JSON parsing;
  otherwise a built-in regex extractor handles the hook schema.

## Tested

Verified with a stdin-driven test harness covering 7 dangerous commands (all
denied with a reason + log entry) and 5 safe commands (all passed through).
