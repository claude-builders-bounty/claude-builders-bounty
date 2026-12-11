# block-destructive — Claude Code pre-tool-use safety hook

Blocks destructive bash commands (`rm -rf`, `DROP TABLE`, `git push --force`,
`TRUNCATE`, `DELETE FROM` without `WHERE`) before Claude Code runs them, and
logs every blocked attempt.

Part of the [claude-builders-bounty#3](https://github.com/claude-builders-bounty/claude-builders-bounty/issues/3) bounty ($100, powered by Opire).

## What it blocks

| Pattern | Why |
|---|---|
| `rm -rf`, `rm -fr`, `rm --recursive`, `rm --force` | Irreversible recursive deletion |
| `DROP TABLE` | Destroys a whole table |
| `TRUNCATE` | Empties a whole table |
| `git push --force` / `-f` / `--force-with-lease` | Rewrites remote history |
| `DELETE FROM` without `WHERE` | Deletes every row |

Normal commands are never touched — the hook inspects the command, finds
nothing destructive, and exits 0 so the call proceeds untouched.

Every blocked attempt is appended to `~/.claude/hooks/blocked.log` with a UTC
timestamp, the reason, the full command, and the project path.

## Install (2 commands)

```bash
mkdir -p ~/.claude/hooks && cp block-destructive.py ~/.claude/hooks/ && chmod +x ~/.claude/hooks/block-destructive.py
```

Then register it in `~/.claude/settings.json`:

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Bash",
        "hooks": [
          { "type": "command", "command": "python3 ~/.claude/hooks/block-destructive.py" }
        ]
      }
    ]
  }
}
```

That's it. Claude Code picks the hook up on the next session.

## How it works

Claude Code pipes a JSON context object to the hook on stdin for every
`PreToolUse` event. The hook reads `tool_name` and `tool_input.command`, runs
the command against a set of destructive patterns, and:

- **exit 0** — allow the call (normal commands, or non-Bash tools)
- **exit 2** — block the call; the text written to stderr is shown to Claude as
  the reason

Logging failures never block a command: if the log file can't be written, the
hook still blocks (or allows) correctly.

## Test it

```bash
echo '{"tool_name":"Bash","tool_input":{"command":"rm -rf /"}}' | python3 ~/.claude/hooks/block-destructive.py; echo "exit=$?"
# exit=2, BLOCKED message on stderr, line appended to ~/.claude/hooks/blocked.log

echo '{"tool_name":"Bash","tool_input":{"command":"ls -la"}}' | python3 ~/.claude/hooks/block-destructive.py; echo "exit=$?"
# exit=0, no output, command proceeds
```

## Files

- `block-destructive.py` — the hook (Python 3.8+, stdlib only, no dependencies)
- `README.md` — this file

## License

MIT
