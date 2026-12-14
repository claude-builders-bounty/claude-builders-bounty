# block-destructive — Claude Code hook that blocks destructive shell commands

> Submission for the bounty [claude-builders-bounty #3](https://github.com/claude-builders-bounty/claude-builders-bounty/issues/3) — "HOOK: Pre-tool-use hook that blocks destructive bash commands" ($100 via Opire).

A single-file Claude Code `PreToolUse` hook (Python 3.8+, standard library only)
that intercepts dangerous shell commands **before** they run — for both the
**Bash** and the **PowerShell** tool, on macOS, Linux and Windows.

## What it blocks

| Pattern | Examples | Notes |
| --- | --- | --- |
| `rm` recursive + force | `rm -rf /tmp/x`, `rm -fr x`, `rm --recursive --force build/`, `sudo rm -rf /home` | flags in any order, short or long; works through `sudo`, `env`, `time`, ... |
| `Remove-Item -Recurse -Force` (PowerShell) | `Remove-Item C:\temp -Recurse -Force`, `rm -rec -fo C:\x` | aliases `rm`, `del`, `erase`, `rd`, `rmdir`, `ri`; PowerShell abbreviations accepted |
| `git push --force` / `-f` | `git push --force origin main`, `git -C repo push -f`, `git push -uf origin` | `--force-with-lease` is allowed on purpose (it is the safe alternative) |
| `DROP TABLE` | `psql -c "DROP TABLE users"` | through known DB clients (`psql`, `mysql`, `mariadb`, `sqlite3`, `sqlcmd`, `osql`, `isql`, `duckdb`, `clickhouse`, `Invoke-Sqlcmd`, ...), or as a bare statement typed straight into the shell |
| `TRUNCATE` | `mysql -e "TRUNCATE TABLE logs"` | same |
| `DELETE FROM` without `WHERE` | `sqlite3 app.db "DELETE FROM sessions"` | same |

## What it does NOT block (conservative parsing)

The hook parses the command — quotes, comments, substitutions, heredocs,
wrappers — instead of grepping the raw string. Dangerous-looking text that is
never executed passes through:

- comments: `ls -la  # rm -rf /tmp`
- quoted strings of commands that do not execute them:
  `echo "rm -rf /"`, `git commit -m "fix: avoid DROP TABLE"`, `grep -r "rm -rf" .`
- SQL with a `WHERE` clause: `psql -c "DELETE FROM users WHERE id = 5"`
- `rm file.txt`, `rm -r build/` (no force), normal `git push origin main`

Text that **is** executed is analysed recursively:
`echo "$(rm -rf /)"`, ``echo `rm -rf /` ``, `sh -c "rm -rf /"`,
`eval "rm -rf /"`, `xargs rm -rf`, `docker exec db rm -rf /data`,
`kubectl exec pod -- rm -rf /x`, bash heredocs
(`psql <<EOF` / `DELETE FROM t` / `EOF`), PowerShell here-strings
(`Invoke-Sqlcmd -Query @"` / `DROP TABLE x` / `"@`).

## Installation (2 commands)

macOS / Linux:

```bash
cp block_destructive.py ~/.claude/hooks/
python3 ~/.claude/hooks/block_destructive.py --install
```

Windows (PowerShell):

```powershell
Copy-Item block_destructive.py $HOME\.claude\hooks\
python $HOME\.claude\hooks\block_destructive.py --install
```

`--install` registers the hook in `~/.claude/settings.json` under
`hooks.PreToolUse` with the matcher `Bash|PowerShell`. It is idempotent, keeps
your other settings and existing hooks, and writes a `settings.json.bak` copy
before changing anything.

To install it for a single project instead, point `--settings` at the project
file (and `--script-path` at wherever you keep the script):

```bash
python3 block_destructive.py --install --settings .claude/settings.json --script-path "$PWD/block_destructive.py"
```

Claude Code usually picks up settings changes automatically (file watcher);
restart it if the hook does not fire. You can verify the registration with
`/hooks` inside Claude Code.

## What happens when a command is blocked

- the tool call is cancelled (the hook exits with code 2, per the
  [Claude Code hooks documentation](https://code.claude.com/docs/en/hooks));
- Claude receives a clear message with the reason(s), a hint for each, and the
  full command, so it can adjust and retry safely;
- the attempt is appended to `~/.claude/hooks/blocked.log` as one structured
  JSON line (timestamp, attempted command, project path, plus tool/session):

```json
{"timestamp": "2026-12-14T10:30:00+01:00", "hook": "block-destructive", "tool": "Bash", "shell": "bash", "cwd": "/home/stefano/myproject", "session_id": "abc123", "command": "rm -rf /tmp/x", "reasons": ["rm_recursive_force"]}
```

Override the log location with `BLOCK_DESTRUCTIVE_LOG=/path/to/file`.

## Escape hatch

- `BLOCK_DESTRUCTIVE_DISABLE=1` in the environment Claude Code runs with makes
  the hook exit 0 without analysing anything (emergency off switch).
- Alternatively remove the hook entry from `~/.claude/settings.json`, or set
  `"disableAllHooks": true` there (standard Claude Code settings).

## Try it without Claude Code

```bash
python3 block_destructive.py --check "rm -rf /tmp/x"     # exit 2, explains why
python3 block_destructive.py --check "ls -la"            # exit 0
python3 block_destructive.py --check --shell powershell "Remove-Item C:\x -Recurse -Force"
```

`--check` exits 2 when the command would be blocked and 0 when it would pass,
so you can script against it.

## Tests

```bash
python3 -m unittest -v test_block_destructive    # 104 tests, stdlib only
```

The suite covers: normal commands that must pass, every blocked pattern, trap
cases (comments/quotes/echo vs. real execution through substitutions, `sh -c`,
`eval`, `xargs`, `docker exec`, heredocs), the hook protocol end-to-end (stdin
JSON, exit codes, stderr message, structured log, JSON output mode), the
escape hatch, and `--install` idempotency.

## Known limitations (deliberate, conservative choices)

- SQL patterns are only checked when the command runs through a known DB
  client; `python -c "... DROP TABLE ..."` or an unlisted client are out of
  scope. Extend `DB_CLIENTS` in the script to add more.
- Deletions indirected through pipes (`ls -R | xargs rm`) are not tracked
  across pipeline segments.
- `git push --force-with-lease` and refspec force (`git push origin +main`)
  are allowed; the issue only asks for `--force` / `-f`.
- The hook is a guardrail that complements Claude Code's permission system,
  not a sandbox: a determined user can always run a command outside Claude
  Code.

## Files

- `block_destructive.py` — the hook (Python 3.8+, stdlib only, macOS/Linux/Windows)
- `test_block_destructive.py` — test suite (`python -m unittest -v`)
- `README.md` — this file
