# Destructive command guard


Install with Python 3.10+: `python install.py`, then restart Claude Code. Installation is opt-in and edits your Claude settings with a backup. Tests use an isolated configuration directory.

The PreToolUse Bash hook reads JSON on stdin, permits with exit 0 and blocks with exit 2 plus a reason on stderr. Blocked commands append JSON lines to `~/.claude/hooks/blocked.log`, recording UTC timestamp, command, project path and reason. The command itself can contain sensitive values; keep this log private. POSIX files are created with mode 600; Windows inherits the user directory ACL.

Blocks recursive+force rm flags, force pushes (including lease and +refspec), DROP TABLE, TRUNCATE and DELETE FROM without WHERE. It checks multiple SQL statements separately, ignores comments/strings when looking for WHERE, and examines nested shell -c arguments. Substitutions and eval are conservatively refused. Ordinary commands have no output and no logging.

This is a static guard, NOT a complete Bash/SQL security boundary. It cannot prove the safety of external scripts, aliases, generated commands, SQL dialect extensions or user-defined functions; parameterized or obfuscated commands may evade detection. Use OS isolation and least privilege for untrusted execution. Run `python -m unittest -v` for safe tests: command strings are inspected, never executed.

Format reference: https://code.claude.com/docs/en/hooks . AI-assisted implementation; no real destructive commands run.
