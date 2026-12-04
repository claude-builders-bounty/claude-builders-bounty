# Destructive Command Blocker — Claude Code Pre-Tool-Use Hook

A safety hook for [Claude Code](https://docs.anthropic.com/en/docs/claude-code/hooks)
that intercepts `bash` tool calls and **blocks destructive commands** before they
run. On a match it logs the attempt and shows Claude a clear explanation, so the
model recovers and proposes a safer alternative.

## What it blocks

| Pattern | Why |
|---|---|
| `rm -rf …` (any recursive delete) | Irreversible file deletion |
| `DROP TABLE` | Drops a database table |
| `git push --force` / `git push -f` | Overwrites shared history (`--force-with-lease` is allowed) |
| `TRUNCATE` | Empties a table |
| `DELETE FROM t` (no `WHERE`) | Deletes every row |
| `mkfs`, `dd … of=/dev/…`, `> /dev/sd…` | Raw-device destruction |

Normal commands (`ls`, `git push origin main`, `rm file.txt`,
`DELETE FROM t WHERE id=…`, `git push --force-with-lease`) pass through
unaffected.

## Install (2 commands)

```bash
# 1. Copy the hook where Claude Code looks for it
cp block-destructive.py ~/.claude/hooks/block-destructive.py

# 2. Register it as a PreToolUse hook for the Bash tool
mkdir -p ~/.claude && cat >> ~/.claude/settings.json <<'EOF'
{
  "hooks": {
    "PreToolUse": [
      { "matcher": "Bash",
        "hooks": [ { "type": "command", "command": "python3 ~/.claude/hooks/block-destructive.py" } ] }
    ]
  }
}
EOF
```

> If `~/.claude/settings.json` already exists, merge the `hooks` block into it
> (don't overwrite your other settings).

## How it works

* Reads the tool-call JSON on **stdin** (the Claude Code hook contract).
* Inspects only the `command` string of `Bash` calls.
* On a match: appends `timestamp  project  reason  command` to
  `~/.claude/hooks/blocked.log` and **exits 2** with the reason on stderr.
  A non-zero exit + stderr is how Claude Code surfaces a block to the model.
* No match → **exit 0**, command runs normally.

## Configuration

Edit the `DANGEROUS` list in `block-destructive.py` to add/remove patterns.
Each entry is a `(regex, reason)` pair — first match wins.

## Test

```bash
echo '{"tool_name":"Bash","tool_input":{"command":"rm -rf /"}}' | python3 block-destructive.py; echo $?   # → 2
echo '{"tool_name":"Bash","tool_input":{"command":"ls"}}'      | python3 block-destructive.py; echo $?   # → 0
```

## Requirements

Python 3.8+ (standard library only — no dependencies).
