# guard.py — PreToolUse hook for Claude Code

Blocks the handful of bash commands that are expensive to undo, logs every block,
and tells Claude why so it can pick a safer command.

## Install (2 commands)

```bash
mkdir -p ~/.claude/hooks && curl -fsSL https://raw.githubusercontent.com/raimilson/claude-guard/main/guard.py -o ~/.claude/hooks/guard.py && chmod +x ~/.claude/hooks/guard.py
```

```bash
python3 - <<'EOF'
import json, pathlib
p = pathlib.Path.home()/".claude/settings.json"
cfg = json.loads(p.read_text()) if p.exists() else {}
cfg.setdefault("hooks", {}).setdefault("PreToolUse", []).append(
    {"matcher": "Bash", "hooks": [{"type": "command", "command": "~/.claude/hooks/guard.py"}]})
p.write_text(json.dumps(cfg, indent=2))
EOF
```

## Blocked patterns

| Pattern | Why |
|---|---|
| `rm -rf` | recursive force delete, no recovery |
| `git push --force` | plain force overwrites teammates' commits (`--force-with-lease` is allowed) |
| `DROP TABLE` | drops data |
| `TRUNCATE` | fast irreversible delete |
| `DELETE FROM` without `WHERE` | wipes every row |

## Behaviour

- Reads the hook JSON on stdin, inspects `tool_input.command`.
- On match: appends one JSON line to `~/.claude/hooks/blocked.log`
  (`ts`, `pattern`, `command`, `cwd`) and exits `2` — exit code 2 blocks the
  tool call and returns the message to Claude.
- No match: exits `0`, untouched flow.
- Bad/missing input: exits `0` (never breaks a session).

## Test

```bash
echo '{"tool_input":{"command":"rm -rf build"}}' | ./guard.py; echo $?   # 2 + message
echo '{"tool_input":{"command":"rm -r build"}}'   | ./guard.py; echo $?   # 0
```

## Uninstall

Remove the `PreToolUse` entry from `~/.claude/settings.json` and delete `~/.claude/hooks/guard.py`.
