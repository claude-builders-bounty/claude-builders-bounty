# Dangerous Command Blocker — Claude Code Pre-Tool-Use Hook

> Intercepts destructive bash commands before execution and blocks them with clear explanations.

## Install (2 commands)

```bash
cp -r hooks/dangerous-block ~/.claude/hooks/dangerous-block
chmod +x ~/.claude/hooks/dangerous-block/block.sh
```

Then add to your `.claude/settings.json`:

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "bash",
        "hooks": ["~/.claude/hooks/dangerous-block/block.sh"]
      }
    ]
  }
}
```

## What It Blocks

| Pattern | Risk | Example |
|---------|------|---------|
| `rm -rf /` | System destruction | `rm -rf / --no-preserve-root` |
| `DROP TABLE` | Data loss | `DROP TABLE users;` |
| `TRUNCATE` | Data wipe | `TRUNCATE TABLE logs;` |
| `DELETE FROM ...` (no WHERE) | Accidental data loss | `DELETE FROM users;` |
| `git push --force` | History rewrite | `git push --force origin main` |
| `> /dev/sda` | Disk overwrite | `dd if=/dev/zero > /dev/sda` |
| `chmod -R 777` | Security hole | `chmod -R 777 /etc` |
| `mkfs.*` | Filesystem destroy | `mkfs.ext4 /dev/sda1` |

## How It Works

1. Claude Code calls the hook before each `bash` tool use
2. The script checks the command against blocked patterns
3. If matched: returns a **reject** response with explanation → command is NOT executed
4. If clean: returns an **allow** response → command proceeds normally

## Log File

Every blocked attempt is logged to `~/.claude/hooks/blocked.log`:

```
2026-12-04T10:34:00Z | /home/user/project | rm -rf / --no-preserve-root
2026-12-04T10:35:12Z | /home/user/other  | DROP TABLE users;
```

## Customize

Edit the `PATTERNS` array in `block.sh` to add or remove patterns.
