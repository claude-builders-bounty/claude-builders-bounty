# Claude Code Pre-Tool-Use Hook

Blocks destructive bash commands (`rm -rf`, `DROP TABLE`, `git push --force`, `TRUNCATE`, `DELETE FROM` without `WHERE`) and logs blocked attempts to `~/.claude/hooks/blocked.log`.

## Installation (2 commands)
1. `mkdir -p ~/.claude/hooks && cp hooks/pre_tool_use.py ~/.claude/hooks/pre_tool_use.py && chmod +x ~/.claude/hooks/pre_tool_use.py`
2. Register `~/.claude/hooks/pre_tool_use.py` under `PreToolUse` (`Bash`) in `~/.claude/settings.json`.
