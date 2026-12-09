# Destructive Bash Guard Hook

A Claude Code `PreToolUse` hook that blocks selected destructive Bash and SQL operations before execution.

## What it blocks

- Recursive forced file removal (`rm` with both recursive and force flags, including common short- and long-option forms).
- `git push` with `--force` or `-f`.
- SQL `DROP TABLE` and `TRUNCATE` statements passed directly or through common `psql`, `mysql`, `mariadb`, and `sqlite3` execute options.
- SQL `DELETE FROM` statements that do not contain a `WHERE` clause before the statement terminator.

The hook returns Claude Code's documented `hookSpecificOutput.permissionDecision: "deny"` response and records blocked attempts as JSON Lines containing a UTC timestamp, attempted command, project path, and matched rule.

**Scope note:** this is a conservative text-level guard, not a complete shell or SQL parser. It does not execute commands, and it cannot guarantee detection of every command hidden by shell expansion, aliases, scripts, or indirect execution. Review the hook and test it in a safe environment before relying on it.

## Install (two commands)

From the repository root, run:

```bash
mkdir -p "$HOME/.claude/hooks" && cp block_destructive.py install_hook.py "$HOME/.claude/hooks/" && chmod 700 "$HOME/.claude/hooks/block_destructive.py" "$HOME/.claude/hooks/install_hook.py"
python3 "$HOME/.claude/hooks/install_hook.py"
```

The installer merges the Bash hook into the existing `~/.claude/settings.json` without replacing other settings or hooks. It is safe to run more than once. If the settings file is invalid JSON or has an unexpected structure, installation stops without overwriting it. Back up your settings before installation.

## Logging

Blocked attempts are appended to `~/.claude/hooks/blocked.log` as one JSON object per line. Set `CLAUDE_HOOK_LOG_PATH` to use a different log path (useful for testing). If the log cannot be written, the hook still denies the matched command and reports the logging failure.

## Tests

Run the standard-library test suite from the repository root:

```bash
python3 -m unittest discover -s tests -v
```
