# Block Destructive Bash — Claude Code Hook

A `pre-tool-use` hook for Claude Code that intercepts dangerous bash commands before they execute.

## What it blocks

| Pattern | Example | Reason |
|---------|---------|--------|
| `rm -rf` | `rm -rf /tmp/foo` | Recursive forced deletion |
| `DROP TABLE` | `DROP TABLE users;` | SQL table destruction |
| `git push --force` | `git push --force origin main` | Forced push |
| `TRUNCATE` | `TRUNCATE table users;` | Table emptying |
| `DELETE FROM` (no WHERE) | `DELETE FROM users;` | Unqualified deletion |

Every blocked attempt is logged to `~/.claude/hooks/blocked.log` with timestamp, command, and project path.

## Installation (2 commands)

```bash
# 1. Install the hook
cp hooks/block-destructive-bash.py ~/.claude/hooks/block-destructive-bash && chmod +x ~/.claude/hooks/block-destructive-bash

# 2. Add to Claude Code settings
cat >> ~/.claude/settings.json << 'EOF'
{
  "hooks": {
    "pre-tool-use": [
      {
        "matcher": "bash",
        "command": "~/.claude/hooks/block-destructive-bash.py"
      }
    ]
  }
}
EOF
```

## Verification

After installation, try running a blocked command in Claude Code:

```
User: rm -rf /tmp/test-folder
Claude: 🚫 Blocked destructive command: rm -rf (recursive forced deletion)
```

Check the log:

```bash
cat ~/.claude/hooks/blocked.log
```

## Requirements

- Python 3.x
- Claude Code with hook support

## License

MIT
