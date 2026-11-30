# Destructive Command Blocker Hook for Claude Code

A `pre-tool-use` hook that intercepts dangerous bash commands before they execute.

## What It Blocks

| Pattern | Example | Reason |
|---------|---------|--------|
| `rm -rf` / `rm -fr` | `rm -rf /`, `rm -fr node_modules` | Recursive force delete — irreversible data loss |
| `DROP TABLE` | `DROP TABLE users;` | Destroys database schema |
| `git push --force` / `-f` | `git push origin main --force` | Rewrites history, can lose commits |
| `git push --force-with-lease` | `git push --force-with-lease` | Still force pushes |
| `TRUNCATE` | `TRUNCATE TABLE logs;` | Removes all rows instantly |
| `DELETE FROM` without `WHERE` | `DELETE FROM users;` | Deletes entire table |

## Installation (2 Commands)

```bash
# 1. Clone or download this repo
git clone https://github.com/claude-builders-bounty/claude-builders-bounty

# 2. Run the installer
python hooks/install.py
```

Or manually:

```bash
mkdir -p ~/.claude/hooks
cp hooks/pre-tool-use-destructive-blocker.py ~/.claude/hooks/pre-tool-use.py
chmod +x ~/.claude/hooks/pre-tool-use.py
```

## How It Works

1. Claude Code runs a Bash tool
2. Hook receives the command via stdin (JSON)
3. Hook checks command against blocked patterns
4. If blocked:
   - Logs to `~/.claude/hooks/blocked.log` (JSONL format)
   - Returns `{"allow": false, "message": "..."}`
   - Claude shows the message and does not execute
5. If allowed: Returns `{"allow": true}`

## Log Format

`~/.claude/hooks/blocked.log` (JSON Lines):

```json
{"timestamp": "2026-11-30T10:15:30.123456", "command": "rm -rf /tmp/test", "project_path": "/home/user/my-project", "reason": "Recursive force delete (rm -rf)"}
{"timestamp": "2026-11-30T10:16:00.789012", "command": "git push --force", "project_path": "/home/user/my-project", "reason": "Git force push (--force)"}
```

## Testing

After installation, try these in Claude Code:

```
> rm -rf /tmp/test
🚫 BLOCKED: Recursive force delete (rm -rf)

Command: rm -rf /tmp/test

This command was blocked because it matches a dangerous pattern...
```

```
> git push --force
🚫 BLOCKED: Git force push (--force)

Command: git push --force

This command was blocked because it matches a dangerous pattern...
```

## Customization

Edit `pre-tool-use-destructive-blocker.py` to add/remove patterns:

```python
BLOCK_PATTERNS = [
    # Add your own patterns
    (r'your-regex-pattern', 'Human-readable reason'),
    # ... existing patterns
]
```

## Uninstall

```bash
rm ~/.claude/hooks/pre-tool-use.py
rm ~/.claude/hooks/blocked.log  # optional
```

## License

MIT