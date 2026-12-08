# Claude Code — Destructive Command Guard Hook

A `PreToolUse` hook that blocks dangerous Bash commands before Claude Code runs them,
logs every block, and tells Claude exactly why it was stopped.

Solves bounty [#3](https://github.com/claude-builders-bounty/claude-builders-bounty/issues/3).

## What it blocks

| Rule | Triggers on |
|------|-------------|
| `rm -rf` | `rm -rf`, `rm -fr`, `rm -r -f`, `rm --recursive --force` |
| `git push --force` | `git push --force`, `git push -f` |
| `DROP TABLE` | `DROP TABLE ...` |
| `TRUNCATE` | `TRUNCATE ...` |
| `DELETE FROM` without `WHERE` | `DELETE FROM users;` but **not** `DELETE FROM users WHERE id = 1;` |

It is quote-aware: `echo 'DROP TABLE users'` passes, while `bash -c "rm -rf /"` and
`psql -c "DROP TABLE users"` are still blocked.

## Install (2 commands)

```bash
mkdir -p ~/.claude/hooks
curl -fsSL https://raw.githubusercontent.com/claude-builders-bounty/claude-builders-bounty/main/hooks/pre-tool-use-guard/pre_tool_use.py -o ~/.claude/hooks/pre_tool_use.py && chmod +x ~/.claude/hooks/pre_tool_use.py
```

Then register it once in `~/.claude/settings.json` (this is config, not a command):

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Bash",
        "hooks": [
          { "type": "command", "command": "python3 ~/.claude/hooks/pre_tool_use.py" }
        ]
      }
    ]
  }
}
```

Restart Claude Code and you're protected.

## How it behaves

- **Exit 0** → the command runs normally.
- **Exit 2** → the command is blocked, and Claude sees the reason on stderr.
- Every block is appended to `~/.claude/hooks/blocked.log`:

```
2026-12-08T14:02:11-05:00	/home/me/project	rm -rf	rm -rf ./build
```

Columns: timestamp · project path · rule · attempted command.

## Test it without Claude Code

```bash
python3 pre_tool_use.py --command "rm -rf ./build";      echo "rm -rf -> exit=$?"
python3 pre_tool_use.py --command "ls -la";              echo "ls     -> exit=$?"
python3 pre_tool_use.py --command "git push --force";    echo "push   -> exit=$?"
python3 pre_tool_use.py --command "DELETE FROM users";   echo "del    -> exit=$?"
```

Expected: `2` for the blocked ones, `0` for `ls -la`.

Full verification (20 cases, 12 blocked / 8 allowed) was run locally; all passed.

## Files

- `pre_tool_use.py` — the hook (Python 3.9+).
- `settings.example.json` — the snippet to merge into `~/.claude/settings.json`.
