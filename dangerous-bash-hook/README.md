# dangerous-bash-hook

A Claude Code `PreToolUse` hook (Python 3, stdlib only) that blocks destructive
bash commands before they run, logs every blocked attempt, and tells Claude why.

Blocked patterns: `rm -rf` (any flag order/form), `DROP TABLE|DATABASE|SCHEMA`,
`TRUNCATE`, `DELETE FROM ...` with no `WHERE`, and `git push --force` / `-f`
(`--force-with-lease` is allowed — it refuses to overwrite unseen history).
Matching is word-pattern based and errs on the block side: the literal words
`DROP TABLE` block even inside an `echo`. Blocked attempts are appended to
`~/.claude/hooks/blocked.log` as `timestamp | pattern | project path | command`.
Everything else passes silently; non-Bash tools are ignored.

## Install (2 commands)

```bash
mkdir -p ~/.claude/hooks && cp block_dangerous_bash.py ~/.claude/hooks/ && chmod +x ~/.claude/hooks/block_dangerous_bash.py
```

Then add the hook to `~/.claude/settings.json`:

```json
{
  "hooks": {
    "PreToolUse": [
      { "matcher": "Bash",
        "hooks": [{ "type": "command",
                    "command": "python3 ~/.claude/hooks/block_dangerous_bash.py" }] }
    ]
  }
}
```

## Test

```bash
python3 test_hook.py   # 25 cases: blocked patterns, allowed commands, logging
```

Exit code 2 from the hook blocks the tool call and shows the stderr reason to
Claude; exit 0 allows it.
