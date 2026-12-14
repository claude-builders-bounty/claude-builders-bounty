# destructive-command-guard

Claude Code `PreToolUse` hook that blocks destructive shell commands before they run.

## Install

```bash
mkdir -p ~/.claude/hooks && cp pre_tool_use.py ~/.claude/hooks/block-destructive.py
```

```bash
python3 - <<'EOF'
import json, pathlib
p = pathlib.Path.home() / ".claude" / "settings.json"
cfg = json.loads(p.read_text()) if p.exists() else {}
hooks = cfg.setdefault("hooks", {}).setdefault("PreToolUse", [])
entry = {"matcher": "Bash", "hooks": [{"type": "command",
         "command": "python3 ~/.claude/hooks/block-destructive.py"}]}
if entry not in hooks:
    hooks.append(entry)
p.write_text(json.dumps(cfg, indent=2))
print("installed")
EOF
```

## What it blocks

| Pattern | Example |
|---|---|
| recursive force delete | `rm -rf build/`, `rm -fr x`, `rm -f -r x` |
| schema destruction | `DROP TABLE users`, `TRUNCATE TABLE logs` |
| unfiltered delete | `DELETE FROM sessions` (no WHERE) |
| history rewrite | `git push --force`, `git push -f`, `git reset --hard` |
| permission blast | `chmod 777 /var/www` |
| raw disk write | `dd if=/dev/zero of=/dev/sda` |
| fork bomb | `:(){ :|:& };:` |

`rm -i file.txt`, `rm -r dir`, `DELETE ... WHERE ...` and `git push origin main` pass through.

## Behaviour

* Payload on stdin (JSON), exit code 2 blocks the call and shows stderr to Claude.
* Every blocked attempt is appended to `~/.claude/hooks/blocked.log` as one JSON line:
  `timestamp`, `command`, `project_path`, `reason`, `session_id`.
* Pure Python 3 standard library, no dependencies.
* Extra rules: drop a `guard_config.json` next to the hook with
  `{"patterns": ["regex"], "messages": {"regex": "reason"}}`.

## Tests

```bash
python3 -m unittest -v test_guard     # 3 tests, 33 cases
```
