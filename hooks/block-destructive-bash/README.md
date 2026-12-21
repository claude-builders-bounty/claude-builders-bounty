# block-destructive-bash — Claude Code PreToolUse hook

Blocks destructive Bash commands **before** Claude Code runs them, tells
Claude why, and logs every blocked attempt. Normal commands are untouched.

## Install (2 commands)

```bash
mkdir -p ~/.claude/hooks && cp block_destructive_bash.py ~/.claude/hooks/
# then merge settings.example.json into ~/.claude/settings.json (or your project's .claude/settings.json)
```

`settings.example.json` wires the hook as a `PreToolUse` matcher for the
`Bash` tool. Requires Python 3.9+ on `PATH` as `python3` (on Windows the
example uses `python` — adjust to your interpreter).

## What is blocked

| Rule | Example blocked command |
|---|---|
| `rm -rf` (recursive + force, incl. `--recursive --force`, `rm -fr`) | `rm -rf /` |
| `DROP TABLE` | `DROP TABLE users;` |
| `TRUNCATE` | `TRUNCATE TABLE cache;` |
| `DELETE FROM` without `WHERE` | `DELETE FROM users;` |
| `git push --force` / `git push -f` | `git push --force origin main` |
| `mkfs.*`, `dd … of=/dev/…`, fork bomb, `> /dev/sd*…`, `curl … \| bash` | (bonus patterns) |

Deliberately **allowed**: `git push --force-with-lease` (the safe
replacement — the block message recommends it), `DELETE ... WHERE ...`,
`rm` without both recursive **and** force flags, all non-Bash tools.

## Deliberate override

Append the marker `claude-hook:allow` to a command you truly intend, e.g.
`rm -rf build # claude-hook:allow`. Overrides are not written to the log.
Use sparingly — that is the point.

## Logging

Every block is appended to `~/.claude/hooks/blocked.log` as one line:

```
[2026-12-21T09:00:00+00:00] rule=rm-rf cwd=/path/to/project command=rm -rf /
```

Override the path with the `CLAUDE_HOOK_LOG` environment variable (the test
suite uses this to avoid touching your real log).

## Try it

```bash
echo '{"tool_name":"Bash","cwd":"/tmp/x","tool_input":{"command":"rm -rf /"}}' \
  | python3 block_destructive_bash.py; echo "exit=$?"   # exit=2, reason on stderr
echo '{"tool_name":"Bash","cwd":"/tmp/x","tool_input":{"command":"ls"}}' \
  | python3 block_destructive_bash.py; echo "exit=$?"   # exit=0
python -m unittest discover -s tests -v                  # 18 tests
```

## Limitations (honest list)

- SQL/git checks run on a normalised lowercase copy of the command, so a
  *quoted string mentioning* `DROP TABLE` (e.g. `grep 'DROP TABLE' src/`)
  can false-positive. Rephrase, or append `claude-hook:allow`.
- The hook sees the command string, not its runtime expansion: variables
  (`rm -rf $DIR`), aliases and scripts invoked by other scripts are not
  resolved. Pair this hook with normal code review; it is a seatbelt, not a vault.
- Malformed hook payloads fail open (exit 0) so a broken payload can never
  brick a session.
