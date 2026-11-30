# Claude Code PreToolUse Safety Hook

`hooks/pretool_guard.py` blocks destructive shell & file operations before a tool runs.

Wire it in `.claude/settings.json`:

```json
{
  "hooks": {
    "PreToolUse": [
      {"matcher": "Bash|Write|Edit", "hooks": [{"type": "command", "command": "python3 hooks/pretool_guard.py"}]}
    ]
  }
}
```

Exit 0 = allow, exit 2 = block. Run tests: `pytest tests/test_pretool_guard.py -q`.
