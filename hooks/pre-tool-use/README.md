# Pre-tool-use Hook: Block Destructive Bash Commands

A Claude Code hook that intercepts dangerous bash commands before execution.

## Blocked Patterns
- `rm -rf`
- `DROP TABLE`
- `git push --force`
- `TRUNCATE`
- `DELETE FROM` without WHERE clause

## Setup
1. Copy `pre_tool_use.py` to `~/.claude/hooks/`
2. Make executable: `chmod +x ~/.claude/hooks/pre_tool_use.py`
3. Add to Claude Code hooks config

## Usage
Automatically intercepts bash commands. Blocked attempts are logged to `~/.claude/hooks/blocked.log`.

## Testing
```bash
echo '{"tool_input":{"command":"rm -rf /"}}' | python3 pre_tool_use.py
# Output: {"decision": "block", "reason": "Blocked: rm -rf (recursive force delete)"}
```
