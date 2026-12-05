# Block Destructive Bash Commands — Claude Code Pre-Tool-Use Hook

A Claude Code `pre-tool-use` hook (Python) that intercepts dangerous bash
commands before they run.

## Installation (2 commands)

```bash
mkdir -p ~/.claude/hooks
cp block_destructive.py ~/.claude/hooks/block_destructive.py
```

Then register it in `~/.claude/settings.json`:

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Bash",
        "hooks": [
          { "type": "command", "command": "python3 ~/.claude/hooks/block_destructive.py" }
        ]
      }
    ]
  }
}
```

## Blocked patterns

- `rm -rf` (and `-fr`, `-r -f`, `-rf` variants)
- `DROP TABLE`
- `TRUNCATE`
- `DELETE FROM ...` without a `WHERE` clause
- `git push --force` / `git push -f`

## Logging

Every blocked attempt is appended to `~/.claude/hooks/blocked.log` with:
timestamp, project path, attempted command, reason.

## Behavior

- Non-Bash tools are never blocked.
- Normal bash commands pass through untouched (exit allow).
- Blocked commands return a `deny` decision with a human-readable reason.
