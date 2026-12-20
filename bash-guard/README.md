# Bash guard for Claude Code

This Python 3.9+ PreToolUse hook runs locally on macOS or Linux. From this directory, review the source and run

```sh
python3 bash_guard.py --install
```

Restart Claude Code and confirm the Bash matcher in `/hooks`. The installer copies the script to `~/.claude/hooks/bash_guard.py` and adds a command to the user settings in `~/.claude/settings.json` (strict JSON). It preserves unrelated settings, skips identical rules and refuses to overwrite different hook code. To uninstall, remove that matcher entry and the copied file.

The hook reads a [Claude Code event](https://code.claude.com/docs/en/hooks) on stdin. It never executes the input. A match exits 2 with a reason on stderr. Other commands continue through normal permission checks. It checks forced recursive rm, forced git push, DROP TABLE, TRUNCATE and DELETE FROM without a WHERE in the same statement.

Each denial appends one JSON line to `~/.claude/hooks/blocked.log` with UTC time, complete command and working directory. Commands may contain secrets. Keep the file private and rotate or delete it locally. A failed log write still blocks the command.

## Check without running any sample command

```sh
python3 test_guard.py
```

The tests install twice in a temporary home and send JSON events to the installed script. They check exit codes, explanations, settings and log records.

This is a guard against common accidents. It uses shell tokenization and SQL pattern matching. Aliases, generated commands, shell expansions, complex SQL, pipelines and nested queries may be misclassified. A WHERE clause alone does not guarantee a narrow delete. Keep normal permission checks and backups enabled.
