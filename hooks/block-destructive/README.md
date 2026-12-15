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
| `git push --force` / `-f` | `git push --force origin main`, `git -C repo push -f`, `git push -uf origin`, `git push -o-ci --force ...` | `--force-with-lease` is allowed on purpose (it still overwrites the remote when the ref matches what you last saw) |
| `DROP TABLE` | `psql -c "DROP TABLE users"` | through known DB clients (`psql`, `mysql`, `mariadb`, `sqlite3`, `sqlcmd`, `osql`, `isql`, `duckdb`, `clickhouse`, `Invoke-Sqlcmd`, ...), or as a bare statement typed straight into the shell |
| `TRUNCATE` | `mysql -e "TRUNCATE TABLE logs"` | same |
| `DELETE FROM` without `WHERE` | `sqlite3 app.db "DELETE FROM sessions"` | same; the `WHERE` must belong to the DELETE itself - one inside a subquery or CTE does not count |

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
`eval "rm -rf /"`, `eval -- rm -rf cache`, `xargs rm -rf`,
`docker exec -i db rm -rf /data`, `kubectl exec -n dev pod -- rm -rf /x`,
Bash heredocs
(`psql <<EOF` / `DELETE FROM t` / `EOF`), PowerShell here-strings
(`Invoke-Sqlcmd -Query @"` / `DROP TABLE x` / `"@`).

## Installation (one command)

From the directory containing `block_destructive.py`, run the command for
your platform.

**macOS / Linux**

```bash
python3 block_destructive.py --install
```

**Windows (PowerShell)**

```powershell
python block_destructive.py --install
```

The installer creates `~/.claude/hooks/` even on an empty home, copies or
updates `block_destructive.py` there, and registers the installed copy in
`~/.claude/settings.json`. It uses the `hooks.PreToolUse` matcher
`Bash|PowerShell` and the [exec form](https://code.claude.com/docs/en/hooks)
with the Python executable in `command` and the script path in `args`.
This keeps backslashes, spaces and literal dollar signs intact on Windows.

Running the installer again leaves a matching synchronous handler unchanged.
A background handler (`async` or
`asyncRewake`) or one with an `if` condition cannot provide full coverage.
The installer checks the executable, arguments and both case-sensitive
tool names. It recognises simple lists, wildcards, omitted matchers and
anchored alternatives such as `^(Bash|PowerShell)$`. For more complex
regular expressions it may add a separate registration.

The installer migrates older single-string registrations in place, keeping
handler options such as `timeout`, `statusMessage` and `onFailure`. It backs
up existing settings to `settings.json.bak` before writing changes.

Supplying `--settings` or `--script-path` registers an existing script
without copying it. For a project-only installation, keep the script in the
project and run the following command from its directory.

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
python3 -m unittest -v test_block_destructive    # 235 tests, stdlib only
```

The suite covers: normal commands that must pass, every blocked pattern, trap
cases (comments/quotes/echo vs. real execution through substitutions, `sh -c`,
`eval`, `xargs`, `docker exec`, heredocs), multiline commands (the C1
regression: a plain newline must never disable the check), SQL comments,
quoted identifiers, PostgreSQL dollar quoting, sibling CTEs, client-specific
query flags, Bash redirection targets, grouped shell options, syntax checks,
heredoc descriptors and delimiters, ANSI-C quoting, multi-argument `eval`,
inherited stdin, container exec options, SQL pipelines, psql metacommand
escapes, RETURNING aliases, TRUNCATE columns, SQL values that start with a
dash, `git push -o` option values (including attached values with dashes),
PowerShell script blocks
(including assigned `switch` expressions and common cmdlet options), parenthesized
arguments, subexpressions, mixed arrays and `-Recurse:$true` switches, Bash
loop headers as data, the hook protocol end-to-end (stdin JSON, exit codes,
stderr message, structured log, JSON output mode), protocol-error and
internal-error logging, UTF-8 commands, concurrent logging, the escape hatch,
`--install` idempotency, exact registration verification (backup paths,
`echo` handlers, async/conditioned handlers, matcher coverage), legacy
migration, a clean-home installation, and an **actual launch through the
generated registration** (direct argv and, on Windows, through Git Bash).

## Design decisions and failure modes

- **Fail open on internal errors — but never silently.** If the parser ever
  raises on unexpected input, the call is allowed (a hook bug must not break
  everyday work), but the anomaly is reported on stderr AND appended to the
  log as an `internal_error` event. Multiline commands are covered by
  regression tests precisely so this path stays rare.
- **Fail closed on protocol errors.** Input that is not valid JSON (or not a
  JSON object) exits 2 and is logged as a `protocol_error` event; the raw
  stdin is never stored.
- **Git and PowerShell simulation flags.** `git push --dry-run --force`
  and `Remove-Item ... -Force -WhatIf` are still blocked: the choice is
  deliberately conservative — a blocked dry-run costs nothing, and `-WhatIf`
  does not guarantee the absence of side effects inside script blocks.
- **Bash syntax checks.** For noninteractive `bash -n` or `bash -o noexec`,
  the hook allows the script supplied by `-c` or stdin. It still checks
  substitutions run by the calling shell, including those in unquoted
  heredocs. `+n` or `+o noexec` re-enables execution. Explicit interactive
  mode (`-i`) and other interpreters are checked conservatively. Syntax
  checks with `sh -n` or `dash -n` can therefore trigger a block.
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
  the short `-f` / `-uf` clusters and the `-o` push-option values are handled
  as described above. `-P` is NOT a `git push` option (per the git CLI
  syntax) and gets no special treatment; an attached `-oVALUE` takes the
  whole rest of the word as its value, dashes included, so the flags after
  it are still seen.

## Known limitations (deliberate, conservative choices)

- SQL patterns are checked when the command runs through a known DB client
  (extend `DB_CLIENTS` in the script to add more) or as a bare statement
  typed straight into the shell (`drop table x`, `delete from t`); SQL hidden
  in files or dynamically generated scripts is out of scope. The hook
  checks the last input redirection on descriptor 0. Unquoted heredoc
  substitutions are checked even on other descriptors.
- Bash output redirects such as `2>log`, `>>trace` and `2>&1` are
  separated from arguments, including before the executable or `-c`.
  Substitutions in filenames are still checked. The hook does not follow
  named descriptors such as `{out}>log`, descriptor copies, reopened pipes
  or process substitutions.
- Bash ANSI-C quotes (`$'...'`) work in arguments, scripts, redirection
  filenames and heredoc delimiters. The hook decodes common escapes such
  as `\'`, `\\`, `\n` and `\t`, plus hexadecimal and octal ASCII bytes.
  For example, `psql -c $'-- cleanup\nDROP TABLE logs;'` is blocked.
  Substitutions inside these quotes are literal until an interpreter
  parses the value as code. Unicode escapes, multibyte sequences and
  generated delimiters can still obscure commands or heredoc boundaries.
- Bash pipeline checks cover a single literal producer feeding `psql`,
  `mysql` or `mariadb`. For `sqlite3` and `duckdb` the client must be bare
  or take one database name. The hook follows common prefixes such as
  `sudo -u postgres` and `env`, plus container exec commands that forward
  stdin (see below). Supported producers include `echo` with optional `-n`,
  a literal `printf` format with simple `\n` escapes, `printf '%s'`,
  `printf '%s\n'` or `printf $'%s\n'` with one argument, and `cat` reading
  a literal heredoc. Redirecting stderr alone leaves the pipe connected.
  Redirecting the producer's stdout or replacing the client's stdin
  overrides the pipe. Other formats, extra stages and generated values
  can hide SQL.
- `psql -c` / `--command`, `-f` / `--file` and `mysql -e` / `--execute`
  override implicit stdin. An explicit `psql -f -` still reads it.
  `psql -l` / `--list` lists databases and skips query execution.
- The hook skips arguments of common psql metacommands such as `\echo`,
  `\set`, `\d`, `\d+`, `\dt`, `\du`, `\dn`, `\l` and `\x`. It handles
  doubled quotes and backslash escapes inside single-quoted arguments and
  recognises `\g` as a query boundary.
  Other metacommands, variable expansion and conditional execution can
  change which SQL reaches the server.
  Backslash escapes assume MySQL's default mode and PostgreSQL's `E'...'`
  strings. The MySQL family treats `#` as a line comment and checks
  `/*! ... */` as executable SQL even if a server version condition might
  prevent execution. Unsupported client options or modes can change results.
- A bare `truncate` command with any flag-like argument is treated as the
  coreutils utility, not as SQL (`truncate --help`, `truncate -s 1M img`
  pass). The SQL detector requires a target and a statement boundary
  (start of input, a semicolon or a psql send command). For `sqlcmd`,
  `osql` and `Invoke-Sqlcmd` it also recognises `TRUNCATE TABLE name`
  after a statement without a semicolon. A bare `TRUNCATE` without a
  target, columns, aliases and `TRUNCATE(x, d)` are left alone.
- For `sqlcmd`, `osql` and `Invoke-Sqlcmd` the hook skips nested block
  comments. A following `SELECT`, `UPDATE`, `INSERT`, `MERGE` or `DELETE FROM`
  at the same nesting level ends the search for a `DELETE` filter. This
  covers common T-SQL batches without semicolons. More complex statement
  boundaries can still be ambiguous.
- SQL `WHERE` detection ignores comments and quoted literals: a `WHERE`
  inside `-- ...`, `# ...`, `/* ... */` or `'...'` does not count as a real
  clause, and destructive words inside a quoted literal are not treated as
  executed SQL.
- Deletions indirected through pipes (`ls -R | xargs rm`) are not tracked
  across pipeline segments.
- PowerShell checks cover control flow, literal blocks called with `&`,
  dot sourcing or `.Invoke()`, and common cmdlets such as
  `ForEach-Object -Process` and `Where-Object -FilterScript`. Blocks passed
  to `Write-Output` or stored in a variable are data. The hook checks
  substitutions in expandable here-strings and leaves single-quoted
  here-strings literal. It recognises literal arguments in simple lists
  and arrays containing variables or numbers. Combining a literal flag
  with a computed element, such as `git push @('origin',$(Get-Date),'--force')`,
  can hide the flag. The hook does not evaluate arbitrary expressions,
  resolve custom invokers or track values across statements. For example,
  `$flag='--force'; git push $flag` can pass.
- Bash `eval` joins multiple arguments with spaces and parses the result
  again. The hook checks both `eval rm -rf cache` and `eval -- rm -rf cache`.
  A single command can inherit stdin, as in `eval -- psql <<< 'DROP TABLE t'`
  or `eval bash` with a heredoc. An input redirect inside the evaluated
  command takes precedence. The hook does not distribute inherited stdin
  across multiple commands or resolve values built from variables.
- For SQL pipelines, heredocs and here-strings, `docker exec` and
  `podman exec` need `-i` or `--interactive` to forward input. The hook
  treats `helm exec` the same way. `kubectl exec` uses `-i` or `--stdin`.
  The hook recognises grouped flags such as `kubectl exec -qi pod -- psql`
  and `docker exec -iuroot db psql`. A value option consumes the rest of
  its group, so the `i` in `-uadmin` or `-csidecar` is part of a name.
  In `-it=false`, only `t` is disabled, just as in `-i -t=false`.
- `docker compose exec` and `docker-compose exec` forward input by default.
  `-T` (`--no-tty`) disables the pseudo-terminal and leaves stdin connected,
  so the hook checks SQL piped to `docker compose exec -T db psql`.
  Docker and Compose detach stdin with `-d` or `--detach`, even with `-i`.
  When stdin is disconnected or disabled (`--interactive=false` or
  `--stdin=false`), the hook still checks remote command arguments and
  substitutions in the calling shell.
- Wrapper support is partial. Unrecognised options with a separate value
  can hide the executable. For example, `xargs rm -rf` is checked, but
  `xargs -n 1 rm -rf`, `nice -n 10 rm -rf cache` and `find -exec` can pass.
- `git push --force-with-lease` and refspec force (`git push origin +main`)
  are allowed; the issue only asks for `--force` / `-f`.
- The hook is a guardrail that complements Claude Code's permission system,
  not a sandbox: a determined user can always run a command outside Claude
  Code.

## Files

- `block_destructive.py` — the hook (Python 3.8+, stdlib only, macOS/Linux/Windows)
- `test_block_destructive.py` — test suite (`python -m unittest -v`)
- `README.md` — this file
