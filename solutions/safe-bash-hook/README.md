# safe-bash — Claude Code hook that blocks destructive commands

A `pre-tool-use` hook that stops Claude Code before it runs something you can't undo.

**Blocks:** `rm -rf`, `git push --force`, `git reset --hard`, `git clean -fd`, `DROP TABLE` / `DROP DATABASE`, `TRUNCATE TABLE`, `DELETE FROM` without `WHERE`, `UPDATE` without `WHERE`, `chmod -R 777 /`, `mkfs`, `dd of=/dev/sd*`, fork bombs.

**Doesn't touch anything else.** `rm -r build`, `rm file.txt`, `git push origin main`, `DELETE FROM users WHERE id=1` all pass through untouched.

## Install (2 commands)

```bash
mkdir -p ~/.claude/hooks && cp block_dangerous.py ~/.claude/hooks/
```

```bash
python3 - <<'EOF'
import json, pathlib
p = pathlib.Path.home()/".claude"/"settings.json"
cfg = json.loads(p.read_text()) if p.exists() else {}
cfg.setdefault("hooks", {}).setdefault("PreToolUse", []).append({
  "matcher": "Bash",
  "hooks": [{"type": "command",
             "command": "python3 ~/.claude/hooks/block_dangerous.py"}]
})
p.parent.mkdir(parents=True, exist_ok=True)
p.write_text(json.dumps(cfg, indent=2))
print("hook registered ->", p)
EOF
```

Restart Claude Code. Done.

## What it does when it fires

Claude gets this back instead of executing:

```
BLOCKED by safe-bash hook: DELETE FROM 没有 WHERE，会删掉整张表
command: DELETE FROM users;

This command was not executed. If it is genuinely what you need:
  1. ask the user to confirm, then run it manually, or
  2. narrow it down (add a WHERE clause, use `git push --force-with-lease`,
     delete a specific path instead of `rm -rf`).
```

And the attempt is logged:

```
~/.claude/hooks/blocked.log
2026-12-03T16:09:43	D:/test	rm -rf 会不可逆地删除目录	rm -rf node_modules
2026-12-03T16:09:51	D:/test	fork bomb	:(){ :|:& };:
```

Format: `ISO时间 \t 项目路径 \t 原因 \t 命令`

## Test results

27 cases, all passing:

```
15/15 dangerous commands blocked
12/12 normal commands passed through
```

Run it yourself:

```bash
python3 test_hook.py
```

## Why the rules are narrow

**False positives kill a hook faster than misses.**

A hook that blocks `rm -r build` "to be safe" gets disabled within a day, and then it protects nothing. So:

- `rm -rf` is blocked; `rm -r` and `rm file` are not — the `-f` is what makes it unrecoverable.
- `DELETE FROM` is only blocked when no `WHERE` appears anywhere in the statement. `DELETE FROM users WHERE id=1` passes.
- `DROP TABLE` / `TRUNCATE` are blocked only in SQL context (inside `sqlite3`/`psql`/`mysql`/`.sql`), so `grep "DROP TABLE" migrations/` still works.
- Commands starting with `#` (comments) are ignored.

## Tuning

Rules live in the `RULES` list at the top of `block_dangerous.py`:

```python
(re.compile(r"\byour_pattern\b", re.I), "why it is dangerous", False),
```

Add your own. The third field is reserved for conditional rules.

To allow a specific escape hatch, either ask the user to run it manually, or narrow the command — that is the intended workflow, not a bypass list.

## Uninstall

```bash
rm ~/.claude/hooks/block_dangerous.py
```

Then remove the `PreToolUse` entry from `~/.claude/settings.json`.

## License

MIT
