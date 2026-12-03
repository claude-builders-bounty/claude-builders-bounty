# Claude Code Hook: Block Destructive Bash Commands

A zero-dependency Python `PreToolUse` hook for Claude Code (`~/.claude/hooks/`) that intercepts destructive shell and SQL commands before execution:

- **Blocked patterns:** `rm -rf`, `git push --force` / `-f`, `DROP TABLE` / `DROP DATABASE`, `TRUNCATE`, and `DELETE FROM` without a `WHERE` clause.
- **Audit logging:** Appends every blocked attempt (`UTC timestamp | project=<path> | command=<cmd>`) to `~/.claude/hooks/blocked.log`.
- **Clear Claude feedback:** Outputs an explicit block message via `stderr` and Claude Code's `PreToolUse` JSON schema (`exit code 2`) while letting safe commands pass untouched (`exit code 0`).

## Installation (2 Commands)

```bash
mkdir -p ~/.claude/hooks && cp hooks/block-destructive-bash/block_destructive_bash.py ~/.claude/hooks/block_destructive_bash.py && chmod +x ~/.claude/hooks/block_destructive_bash.py
python3 -c 'import json,pathlib;p=pathlib.Path.home()/".claude/settings.json";d=json.loads(p.read_text()) if p.exists() else {};d.setdefault("hooks",{}).setdefault("PreToolUse",[]).append({"matcher":"Bash","hooks":[{"type":"command","command":"python3 ~/.claude/hooks/block_destructive_bash.py"}]});p.write_text(json.dumps(d,indent=2))'
```
