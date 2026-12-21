# PreToolUse Hook: Block Destructive Bash Commands

A Claude Code `PreToolUse` hook that intercepts dangerous bash commands
**before** they run, blocks them, and logs every attempt.

## What it blocks

| Pattern | Why |
|---|---|
| `rm -rf` | recursive force-delete of files/directories |
| `DROP TABLE` | dropping a database table |
| `TRUNCATE` | truncating a table (deletes all rows) |
| `git push --force` / `-f` | overwrites remote history |
| `DELETE FROM` without `WHERE` | deletes every row |

Normal commands pass through untouched (exit 0, no output).

## Install (2 commands)

```bash
mkdir -p ~/.claude/hooks && cp block_destructive.py ~/.claude/hooks/
```

Then add to `~/.claude/settings.json`:

```json
{
  "hooks": {
    "PreToolUse": [
      { "matcher": "Bash", "hooks": [
        { "type": "command", "command": "python3 ~/.claude/hooks/block_destructive.py" }
      ]}
    ]
  }
}
```

## Behaviour

- **Blocked command** → a clear message is printed to stderr and the hook exits
  with code `2`, which tells Claude Code to stop the tool call. The attempt is
  appended to `~/.claude/hooks/blocked.log` as
  `timestamp<TAB>pattern<TAB>project path<TAB>command`.
- **Safe command** → exit `0`, no output, no interference.

## Test it

```bash
echo '{"tool_name":"Bash","tool_input":{"command":"rm -rf /"}}' | python3 block_destructive.py; echo "exit=$?"
# -> prints the block message, exit=2

echo '{"tool_name":"Bash","tool_input":{"command":"ls -la"}}' | python3 block_destructive.py; echo "exit=$?"
# -> no output, exit=0
```

## Files

- `block_destructive.py` — the hook
- `README.md` — this file
