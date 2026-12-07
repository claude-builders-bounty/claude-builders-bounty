# destructive-guard

A Claude Code **PreToolUse hook** that blocks destructive bash commands
before they run — `rm -rf`, `DROP TABLE`, `git push --force`, `TRUNCATE`,
and `DELETE FROM` without a `WHERE` clause — logs every block to
`~/.claude/hooks/blocked.log`, and tells Claude *why* in the deny reason.

Python 3 stdlib only. No other dependencies.

## Install (1 command)

```bash
bash destructive-guard/install.sh
```

That copies `hook.py` → `~/.claude/hooks/destructive-guard.py`, registers a
`PreToolUse` hook (matcher `Bash`) in `~/.claude/settings.json` — merging
with whatever settings already exist, idempotently — and smoke-tests the
result. Start a new Claude Code session to pick it up.

To undo: delete `~/.claude/hooks/destructive-guard.py` and the PreToolUse
entry it added to `~/.claude/settings.json`.

## What it blocks

| Pattern | Why | Escapes |
|---|---|---|
| `rm -rf` (any spelling: `-fr`, `-r -f`, `--recursive --force`, `sudo rm`, `/bin/rm`, inside `find -exec`) | a typo'd path wipes a whole tree, no confirmation | `rm -r` / `rm -i` when you want prompts |
| `DROP TABLE` (any case, `IF EXISTS` included) | table *and* all rows gone | `DELETE FROM ... WHERE` |
| `TRUNCATE [TABLE] x` | empties the table in one shot | `DELETE FROM ... WHERE` |
| `git push --force` / `-f` / `+refspec` | overwrites remote history nobody has fetched | `--force-with-lease` (allowed on purpose — it fails when the remote moved) |
| `DELETE FROM x` **without** `WHERE` in the same statement | full-table wipe by accident | add a `WHERE`, or confirm the wipe |

Matching is per shell statement, so `rm build && grep -rf src .` blocks only
the `rm` part, and `DELETE FROM a; DELETE FROM b WHERE x=1` blocks only the
first statement. The `rm`/`push` rules treat `&&`, `||`, `;`, `|`, parens and
newlines as separators; the `DELETE FROM` rule splits on `;`, `&&`, `||` but
*not* newlines, so multi-line SQL with the `WHERE` on the next line passes.
Quoted sub-commands count too: `psql app -c "DROP TABLE staging"` blocks.

A blocked command is answered with the documented PreToolUse shape:

```json
{
  "hookSpecificOutput": {
    "hookEventName": "PreToolUse",
    "permissionDecision": "deny",
    "permissionDecisionReason": "destructive-guard blocked this command:\n  • rm -rf removes a whole tree ..."
  }
}
```

Claude sees the reason and can adjust (add a `WHERE`, switch to
`--force-with-lease`, ask the user). When the user confirms a block *is*
intended, Claude re-runs the command with `# dg-ok` appended — a bash
comment the hook recognises as the escape hatch (`rm -rf dist # dg-ok`).
Everything else gets **silence** — exit 0 with no output means "no
decision", so the normal permission flow applies untouched. The guard
never pre-approves anything.

## blocked.log

Every block appends one tab-separated line to `~/.claude/hooks/blocked.log`
(override with `DESTRUCTIVE_GUARD_LOG`, bypass entirely with
`DESTRUCTIVE_GUARD_DISABLE=1`):

```
<ISO-8601 timestamp>\tBLOCKED\t<rule(s)>\t<cwd>\t<JSON-encoded command>
```

Example (see `examples/blocked.log`):

```
2026-12-08T02:00:36+08:00	BLOCKED	rm-rf	/Users/me/api	"rm -rf dist"
```

Rules are `rm-rf`, `drop-table`, `truncate`, `delete-no-where`,
`push-force`; a command that trips several logs them joined with `+`
(e.g. `rm-rf+drop-table`). Marked (`# dg-ok`) commands are never logged —
the log is exactly the set of attempts the guard stopped.

## Design decisions

- **`--force-with-lease` is allowed.** It's the safe force-push: it fails
  when the remote branch moved, so history can't be silently clobbered.
  Bare `--force`, `-f`, and `+refspec` are not.
- **`rm -r` and `rm -f` alone pass.** Only the recursive+force combination
  is unrecoverable-by-default; `rm -r`/`rm -f` still prompt or are scoped.
- **`truncate -s N file` passes.** Coreutils `truncate` resizes; SQL
  `TRUNCATE` wipes. Only the SQL shape (bare or `TABLE`-prefixed name)
  blocks.
- **Fails open.** Malformed stdin, a missing `command`, an internal error —
  the call goes through with a stderr warning. A guard bug must not wedge
  a session.
- **The escape hatch is a comment, not a flag.** The hook is stateless, so
  a confirmed command would otherwise be denied forever. `# dg-ok` rides
  along as a bash comment — invisible to the shell, recognised by the
  hook, and taught to Claude in every deny reason.
- **Non-Bash tools are ignored** (the matcher is `Bash` anyway; the hook
  double-checks `tool_name` so hand-fed payloads stay predictable).

## Files

```
destructive-guard/
├── hook.py          # the hook — python3 stdlib only, ~300 lines
├── install.sh       # 1-command installer (copy + settings merge + smoke test)
├── test.sh          # 67-check test suite
├── README.md        # this file
└── examples/
    ├── blocked.log          # sample log output
    └── session-transcript.md # what a block looks like inside Claude Code
```

## Tests

```bash
bash test.sh
```

67 checks: every blocked pattern and its spellings, every benign pass-through
(`rm -r`, `git push`, `--force-with-lease`, `truncate -s`, `DELETE ... WHERE`),
the `# dg-ok` escape hatch, the deny-JSON shape, fail-open on malformed/empty
input, the disable switch, blocked.log field-by-field (timestamp format, rule
names, per-run cwd, JSON command, multi-rule lines, marker lines absent), and
the installer (fresh install, idempotency, settings merge preserving existing
keys, corrupt-settings backup, installed hook actually denies).

## License

MIT — same as the bounty it was built for.