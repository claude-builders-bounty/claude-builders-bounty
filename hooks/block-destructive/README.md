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
mkdir -p ~/.claude/hooks && cp block_destructive.py ~/.claude/hooks/
python3 ~/.claude/hooks/block_destructive.py --install
```

Windows (PowerShell):

```powershell
New-Item -ItemType Directory -Force -Path "$HOME\.claude\hooks" | Out-Null; Copy-Item block_destructive.py "$HOME\.claude\hooks\"
python "$HOME\.claude\hooks\block_destructive.py" --install
```

Both steps work on an empty home directory: the first command creates
`~/.claude/hooks/` when it does not exist yet, and `--install` creates the
settings directory on its own.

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
  full command, plus an explicit instruction NOT to retry the destructive
  operation through Claude Code (if it is really intended, the user should
  run it in their own terminal);
- the attempt is appended to `~/.claude/hooks/blocked.log` as one structured
  JSON line (timestamp, attempted command, project path, plus tool/session):

```json
{"timestamp": "2026-12-14T10:30:00+01:00", "hook": "block-destructive", "event": "blocked", "tool": "Bash", "shell": "bash", "cwd": "/home/stefano/myproject", "project_path": "/home/stefano/myproject", "session_id": "abc123", "command": "rm -rf /tmp/x", "reasons": ["rm_recursive_force"]}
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
python3 -m unittest -v test_block_destructive    # 154 tests, stdlib only
```

The suite covers: normal commands that must pass, every blocked pattern, trap
cases (comments/quotes/echo vs. real execution through substitutions, `sh -c`,
`eval`, `xargs`, `docker exec`, heredocs), multiline commands (the C1
regression: a plain newline must never disable the check), SQL comments and
quoted literals, `git push -o` option values, PowerShell script blocks and
`-Recurse:$true` switches, the hook protocol end-to-end (stdin JSON, exit
codes, stderr message, structured log, JSON output mode), protocol-error and
internal-error logging, UTF-8 commands, concurrent logging, the escape hatch,
`--install` idempotency and a clean-home installation.

## Design decisions and failure modes

- **Fail open on internal errors — but never silently.** If the parser ever
  raises on unexpected input, the call is allowed (a hook bug must not break
  everyday work), but the anomaly is reported on stderr AND appended to the
  log as an `internal_error` event. Multiline commands are covered by
  regression tests precisely so this path stays rare.
- **Fail closed on protocol errors.** Input that is not valid JSON (or not a
  JSON object) exits 2 and is logged as a `protocol_error` event; the raw
  stdin is never stored.
- **Simulation flags do not bypass the block.** `git push --dry-run --force`
  and `Remove-Item ... -Force -WhatIf` are still blocked: the choice is
  deliberately conservative — a blocked dry-run costs nothing, and `-WhatIf`
  does not guarantee the absence of side effects inside script blocks.
- **Log privacy.** The log stores full commands and can be sensitive, so on
  POSIX it is created with mode `0600` (an existing file keeps its
  permissions). Concurrent hook processes serialise their appends with an
  advisory lock (`fcntl.flock` / `msvcrt.locking`), so simultaneous blocks
  cannot lose or interleave entries. Every line carries `project_path`
  (`CLAUDE_PROJECT_DIR`, falling back to the event `cwd`) plus `cwd`,
  timestamp, tool, session and reasons.
- **UTF-8 everywhere.** stdin/stdout/stderr are forced to UTF-8 (with
  replacement on errors), because Windows pipes default to the locale code
  page while Claude Code always speaks UTF-8; the hook behaves the same
  regardless of the shell that launches it.
- **`-f` is a documented extension.** The issue asks for `git push --force`;
  the short `-f` / `-uf` clusters and the `-o`/`-P` push-option values are
  handled as described above.

## Known limitations (deliberate, conservative choices)

- SQL patterns are checked when the command runs through a known DB client
  (extend `DB_CLIENTS` in the script to add more) or as a bare statement
  typed straight into the shell (`drop table x`, `delete from t`); SQL hidden
  in files, scripts, or piped into unlisted clients is out of scope.
- SQL `WHERE` detection ignores comments and quoted literals: a `WHERE`
  inside `-- ...`, `# ...`, `/* ... */` or `'...'` does not count as a real
  clause, and destructive words inside a quoted literal are not treated as
  executed SQL.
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
