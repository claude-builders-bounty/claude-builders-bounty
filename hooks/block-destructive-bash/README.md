# Block Destructive Bash Commands (`PreToolUse` Hook)

A zero-dependency Python `PreToolUse` hook for Claude Code that intercepts destructive shell and SQL commands before execution, logs blocked attempts to `~/.claude/hooks/blocked.log`, and returns a clear explanation to Claude.

## Blocked Patterns
- `rm -rf` / `rm -fr` / `rm --recursive --force`
- `DROP TABLE` / `DROP DATABASE`
- `git push --force` / `git push -f` / `git push --force-with-lease`
- `TRUNCATE` (`TRUNCATE TABLE ...`)
- `DELETE FROM <table>` without a `WHERE` clause (`DELETE FROM users WHERE id = 1` remains allowed)

## Quick Installation (2 Commands)

1. Copy the hook script into `~/.claude/hooks/`:
   ```bash
   mkdir -p ~/.claude/hooks && cp hooks/block-destructive-bash/block_destructive_bash.py ~/.claude/hooks/ && chmod +x ~/.claude/hooks/block_destructive_bash.py
   ```

2. Register the `PreToolUse` matcher in `~/.claude/settings.json` (see `settings.example.json`):
   ```bash
   python3 -c 'import json, pathlib; p=pathlib.Path.home()/".claude/settings.json"; p.parent.mkdir(parents=True, exist_ok=True); d=json.loads(p.read_text()) if p.exists() else {}; d.setdefault("hooks",{}).setdefault("PreToolUse",[]).append({"matcher":"Bash","hooks":[{"type":"command","command":"python3 ~/.claude/hooks/block_destructive_bash.py"}]}); p.write_text(json.dumps(d,indent=2))'
   ```

## Audit Log Format
Every blocked execution is appended to `~/.claude/hooks/blocked.log`:
```text
2026-12-07T18:15:00+00:00 | project=/path/to/repo | rule=rm_rf | command=rm -rf /tmp/data
```

## Running Tests
```bash
pytest hooks/block-destructive-bash/tests
```
