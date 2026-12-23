# Pre-tool-use Hook: Block Destructive Bash Commands

A Claude Code `PreToolUse` hook that inspects every `Bash` tool call and
blocks commands that could irreversibly destroy data or history.

## What it blocks

| Pattern | Example |
|---|---|
| `rm` recursive + force | `rm -rf /`, `rm -fr dir`, `rm -r -f x`, `rm --recursive --force x`, `rm -Rf x` |
| `DROP TABLE` | `DROP TABLE users;` |
| `TRUNCATE` | `TRUNCATE TABLE orders;` |
| `DELETE FROM` without `WHERE` | `DELETE FROM users;` (allowed if `WHERE` present) |
| `git push --force` / `-f` | `git push --force origin main` (`--force-with-lease` is allowed) |

Safe commands (e.g. `ls`, `git status`, `DELETE FROM t WHERE id=1`) pass through.

## Install (≤ 2 commands)

```bash
mkdir -p ~/.claude/hooks && cp main.py ~/.claude/hooks/block-destructive-bash.py && chmod +x ~/.claude/hooks/block-destructive-bash.py
python3 - <<'PY'
import json, pathlib
p = pathlib.Path.home() / ".claude" / "settings.json"
p.parent.mkdir(parents=True, exist_ok=True)
cfg = json.loads(p.read_text()) if p.exists() else {}
cfg.setdefault("hooks", {}).setdefault("PreToolUse", [])
entry = {"matcher": "Bash", "hooks": [{"type": "command", "command": "python3 ~/.claude/hooks/block-destructive-bash.py"}]}
if entry not in cfg["hooks"]["PreToolUse"]:
    cfg["hooks"]["PreToolUse"].append(entry)
p.write_text(json.dumps(cfg, indent=2))
print("Installed hook into", p)
PY
```

## Quick test

```bash
echo '{"tool_name":"Bash","tool_input":{"command":"rm -rf /"},"cwd":"/tmp"}' \
  | python3 ~/.claude/hooks/block-destructive-bash.py
# → exits with code 2 and prints blocking reason to stderr

echo '{"tool_name":"Bash","tool_input":{"command":"ls -la"},"cwd":"/tmp"}' \
  | python3 ~/.claude/hooks/block-destructive-bash.py
# → exits with code 0 (allowed)
```

## Logs

Every blocked attempt is appended as one JSON line to
`~/.claude/hooks/blocked.log` with fields: `timestamp` (ISO-8601), `command`, `project_path`, `reason`.

## Behavior notes

- **Fail-open**: if the hook itself errors, the command is allowed so normal
  workflows are never broken.
- **No network, no external deps**: pure Python stdlib, runs in a few ms.
- **`--force-with-lease`** is intentionally allowed (safer than `--force`).
- **`DELETE FROM ... WHERE ...`** is allowed; only `DELETE FROM` without a
  `WHERE` clause in the same statement is blocked.
- **Windows**: works with `python3` on PATH; adjust the command in
  `settings.json` if your interpreter is `py` or `python`.
