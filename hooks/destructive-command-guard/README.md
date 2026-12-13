# Destructive-command guard for Claude Code

A `PreToolUse` hook that stops `rm -rf`, `DROP`/`TRUNCATE`, `DELETE FROM` without a
`WHERE`, and `git push --force` before the shell ever sees them.

## Install (2 commands)

```bash
mkdir -p ~/.claude/hooks && cp block_destructive.py ~/.claude/hooks/ && chmod +x ~/.claude/hooks/block_destructive.py
python3 - <<'EOF'
import json, os, pathlib
p = pathlib.Path.home() / ".claude" / "settings.json"
cfg = json.loads(p.read_text()) if p.exists() else {}
hooks = cfg.setdefault("hooks", {}).setdefault("PreToolUse", [])
hooks.append({"matcher": "Bash", "hooks": [{"type": "command",
  "command": "python3 " + str(pathlib.Path.home() / '.claude/hooks/block_destructive.py')}]})
p.write_text(json.dumps(cfg, indent=2))
EOF
```

Restart Claude Code. That is the whole install.

## What it blocks

| Pattern | Example |
|---|---|
| `rm -rf` (any flag order, incl. `-r -f`, `-fr`) | `rm -rf ./dist` |
| `DROP TABLE/DATABASE/SCHEMA/VIEW` | `DROP TABLE users;` |
| `TRUNCATE TABLE` | `TRUNCATE TABLE events` |
| `DELETE FROM` with no `WHERE` | `DELETE FROM orders` |
| `git push --force` / `-f` | `git push origin main -f` |

**Allowed on purpose:** `git push --force-with-lease` — it refuses to clobber
commits you have not fetched. Blocking it would push people toward the unsafe flag.

## What happens when it fires

Claude gets a deny decision with the reason, so it can propose a narrower command
instead of retrying blindly:

```
Blocked by destructive-command guard (rm-rf).
Command: rm -rf ./dist
Why: rm -rf deletes a directory tree with no prompt and no undo.
```

Every block is appended to `~/.claude/hooks/blocked.log`, one JSON object per line:

```json
{"ts":"2026-12-13T12:41:07Z","rule":"rm-rf","command":"rm -rf ./dist","project":"/Users/me/app"}
```

`jq -r '.command' ~/.claude/hooks/blocked.log` answers "what did the agent try last week".

## Testing

```bash
python3 test_block_destructive.py
# OK — 11 blocked, 10 allowed
```

The suite feeds hook payloads over stdin exactly like Claude Code does, and checks
both directions: destructive commands must be denied, and normal ones (`rm notes.txt`,
`rm -r ./cache`, `git push origin feature/x`, `DELETE FROM users WHERE id = 1`)
must pass untouched.

## Limits, stated honestly

This is a guard rail, not a sandbox. It matches the shapes of destructive commands;
it does not parse shell. A command assembled at runtime
(`bash -c "$(echo cm0gLXJmIC8= | base64 -d)"`) will not match, and that is a
conscious trade: a hook that tries to interpret arbitrary shell and fails closed
will eventually block a legitimate build and get uninstalled.

If you need enforcement rather than a warning light, run the agent inside a
container with a read-only mount and let the kernel be the guard.
