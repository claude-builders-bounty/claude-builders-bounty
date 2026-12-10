# Block Destructive Commands — Claude Code PreToolUse Hook

A [Claude Code](https://code.claude.com/docs/en/hooks) `PreToolUse` hook that
blocks destructive Bash commands before they run. It reads the hook's JSON
payload from stdin, inspects the `Bash` command, and exits `2` to block the
tool call — or exits `0` to let safe commands through.

## What it blocks

| Command pattern | Why |
| --- | --- |
| `rm -rf` (incl. `sudo rm -rf`, `rm -r -f`, `rm --recursive --force`, chained after `&&` / `;` / `\|`) | Recursively force-deletes files; irreversible |
| `git push --force` / `git push -f` | Overwrites remote history |
| `DROP TABLE ...` | Permanently deletes a database table |
| `TRUNCATE ...` | Removes all rows from a table |
| `DELETE FROM ...` without a `WHERE` clause | Deletes every row in the table |

Safe look-alikes are allowed: `rm file.txt`, `git push --force-with-lease`,
`DELETE FROM users WHERE id = 1`, and `echo "rm -rf /"` (quoted text) all
pass through. Non-Bash tools, empty commands, and malformed JSON also exit
`0` — the hook fails open so it never blocks a tool call by accident.

## Install (2 commands)

```bash
mkdir -p ~/.claude/hooks && cp block_destructive_commands.py ~/.claude/hooks/
```

Then register it in `~/.claude/settings.json` — copy
`settings.snippet.json` into the `"hooks"` section (see that file), or
merge it with your existing hooks config. No dependencies beyond Python 3
(stdlib only).

## How it works

1. Claude Code invokes the hook with the `PreToolUse` JSON payload on stdin.
2. The hook extracts `tool_input.command` and checks it against the patterns
   in `block_destructive_commands.py`.
3. On a match it writes a short explanation to stderr, appends a
   tab-separated audit row (timestamp, matched rule, project directory,
   command) to `~/.claude/hooks/blocked.log`, and exits `2` — Claude Code
   blocks the tool call. Otherwise it exits `0`.

## Test it

```bash
echo '{"tool_name":"Bash","tool_input":{"command":"rm -rf /"}}' \
  | python3 ~/.claude/hooks/block_destructive_commands.py; echo "exit: $?"
# BLOCKED by block-destructive-commands hook. ... exit: 2

echo '{"tool_name":"Bash","tool_input":{"command":"ls -la"}}' \
  | python3 ~/.claude/hooks/block_destructive_commands.py; echo "exit: $?"
# exit: 0
```
