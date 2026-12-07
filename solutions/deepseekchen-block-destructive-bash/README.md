# block-destructive-bash

A Claude Code `PreToolUse` hook that stops the shell commands that end a
session badly: `rm -rf /`, `git reset --hard`, force-push, `dd` into a block
device, `curl … | bash`, fork bombs, `DROP TABLE`, `DELETE FROM` without a
`WHERE`.

It parses the command instead of matching substrings: `echo 'DROP TABLE users'`,
`git commit -m "docs: never git push --force"` and `mv /tmp/a /tmp/b` pass,
while `sudo -u root rm -rf /`, `bash -c 'rm -rf /'`, `git -C . push --force`
and `git push origin +main` are blocked.

## Install (2 commands)

```bash
python3 install.py        # copies the hook into .claude/hooks/ and merges settings.json
# restart Claude Code
```

No dependencies beyond `python3` (3.8+). `install.py` is idempotent, never
overwrites other hooks, and records the interpreter that ran it (so the hook
also works on Windows, where `python3` is often a Microsoft Store stub). Pass a
project path (`python3 install.py ../my-app`) to install into another project.

## Behaviour

| exit code | meaning |
|---|---|
| `0` | command allowed |
| `2` | command blocked; the reason is printed to stderr (Claude Code shows it to the model) |

On a block the hook appends one line to `~/.claude/hooks/blocked.log`:

```
2026-12-07T21:30:12+00:00 | /path/to/project | "rm -rf /" | recursive delete of a system directory (/)
```

Timestamp (UTC, ISO-8601), project path (the payload `cwd`, falling back to
`CLAUDE_PROJECT_DIR`), the attempted command JSON-escaped so a newline cannot
split the record, and the reason. Override the log path with
`BLOCK_DESTRUCTIVE_LOG` — tests do this to stay out of your home directory.

## What it catches

- recursive delete of `/`, `~`, `$HOME`, `*`, `..`, an ancestor of the project
  or a system/top-level directory (`/etc`, `/usr`, `/home`, `/var`, …) — also
  behind `sudo`, `doas`, `env`, `command`, `exec`, `nohup`, `nice`, `timeout`,
  `time`, `flock`, and also when spelled `/bin/rm` or run via `bash -c '…'`,
  `eval '…'`, `$(…)` or backticks
- `git reset --hard`, `git clean -fdx` (dry run `-n`/`-nd` passes),
  `git push --force`/`-f`/`+refspec` (including `git -C … push --force`),
  `git checkout -- .`
- `DROP TABLE/DATABASE/SCHEMA`, `TRUNCATE`, `DELETE FROM` without `WHERE`,
  `ALTER TABLE` — in `psql`/`mysql`/`sqlite3` commands and in heredocs
- `dd of=/dev/…`, `mkfs*`, `find -delete`, `find -exec rm`, `xargs rm`
- `chmod -R … /`, `chown -R … /`, `mv … /`
- `curl … | sh`, `wget … | bash`
- fork bombs, `shutdown`/`reboot`, `kill -9 -1`, `killall`, `truncate` of `/etc`
  and `/usr` files, `shutdown`/`reboot`/`poweroff`

## Limits (honest)

It is a safety net, not a sandbox. It does not understand `make`, shell
functions, variables resolved at runtime, obfuscated payloads, or destructive
actions performed by `python -c`/`node -e` one-liners. It also cannot see a
pipeline whose destructive command comes after a non-`curl` producer. Treat it
as one layer; keep real sandboxing and backups.

## Test

```bash
python3 -m unittest discover -s tests -p "test_*.py"
```

9 tests covering 70 commands that must block and 39 that must pass, plus the
exit-code contract, log escaping, malformed payloads and `install.py`
idempotence (including `{"hooks": null}` and malformed settings).

## Extending

`check(command, cwd)` returns `(reason, safer)` for the first destructive
command, or `None`. Add a branch in `_segment_reason` or a table entry in
`SYSTEM_PREFIXES`; the reason is what the model sees, so make it actionable.
