# destructive-bash-hook — Claude Code PreToolUse hook

A single-file Python hook that intercepts bash commands **before** Claude Code runs them and blocks the ones you never want out of an autonomous session:

| Blocked | Also caught when… |
|---|---|
| `rm -rf` (any spelling: `-fr`, `-r -f`, `--recursive --force`) | prefixed with `sudo`, chained with `&&` / `;`, or nested inside `bash -c "…"` wrappers |
| SQL `DROP TABLE`, `TRUNCATE`, `DELETE FROM` without `WHERE` | quoted inside `psql -c` / `sqlite3` / `mysql -e` arguments |
| `git push --force` | written as `git <flags> push --force` — while **`--force-with-lease` stays allowed on purpose** |

Every blocked attempt is logged to `~/.claude/hooks/blocked.log` with timestamp, the attempted command, and the project path:

```
2026-12-10T14:03:22+01:00	rm -rf ./build	C:\projects\myapp
```

Harmless commands pass through silently, non-Bash tools are ignored, and malformed hook input fails open — the hook can never wedge a session.

## Install (2 commands)

```bash
mkdir -p ~/.claude/hooks && cp block_destructive.py ~/.claude/hooks/
python3 ~/.claude/hooks/block_destructive.py --install
```

That's it. `--install` registers the hook in `~/.claude/settings.json` under `hooks.PreToolUse` (matcher `Bash`), backs up any existing settings file to `settings.json.bak`, and preserves everything else in it. Running `--install` twice won't duplicate the entry.

To remove it later:

```bash
python3 ~/.claude/hooks/block_destructive.py --uninstall
```

## How it works

Claude Code feeds each PreToolUse hook a JSON payload on stdin. This hook parses it, and on a match prints an explanation to stderr and exits `2` (the documented "block this tool call" contract) — Claude sees the reason and can adapt, e.g. by moving files to trash or adding a `WHERE` clause. Everything else exits `0` silently.

Detection is pattern-based and deliberately conservative:

- `rm` only counts in shell *command position*, so `echo "rm -rf"` and commit messages like `"docs: explain rm -rf"` pass through, while a real `rm -rf` — even nested in `bash -lc "rm -rf dist"` — is caught.
- SQL patterns scan the full command text, case-insensitively.
- `--force-with-lease` is treated as its own token and never blocked.

## Test it

```bash
python3 tests/test_hook.py
```

Stdlib-only suite (no pytest): the full block/allow matrix from the issue's acceptance criteria, nested-shell cases, the `blocked.log` format, the JSON-stdin exit-code contract, and `--install` idempotency.

Requires only Python 3.9+ (standard library). No dependencies, ever.
