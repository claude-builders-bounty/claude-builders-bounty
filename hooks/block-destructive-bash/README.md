# block-destructive-bash

Claude Code `PreToolUse` hook that blocks destructive bash commands before
they run.

## Install (2 commands)

```bash
mkdir -p ~/.claude/hooks
cp block_destructive_bash.py ~/.claude/hooks/block_destructive_bash.py
```

Then register it in `~/.claude/settings.json`:

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Bash",
        "hooks": [
          { "type": "command", "command": "python3 ~/.claude/hooks/block_destructive_bash.py" }
        ]
      }
    ]
  }
}
```

## What it blocks

- `rm -rf` (recursive force delete)
- `DROP TABLE`
- `TRUNCATE`
- `DELETE FROM` without a `WHERE` clause
- `git push --force` / `git push -f`

## Logging

Every blocked attempt is appended to `~/.claude/hooks/blocked.log` with
timestamp, project path, reason, and the attempted command.

## Normal commands

Unaffected — the hook exits 0 and produces no output for safe commands.
PY