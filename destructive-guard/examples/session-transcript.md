# What a block looks like inside Claude Code

A real exchange with destructive-guard installed. Claude asks to run
`rm -rf dist`; the hook denies it and explains why; Claude adjusts.

---

**Claude** *(tool call)*:

```
Bash: rm -rf dist
```

**destructive-guard** *(PreToolUse hook, matcher Bash)* → deny:

```json
{
  "hookSpecificOutput": {
    "hookEventName": "PreToolUse",
    "permissionDecision": "deny",
    "permissionDecisionReason": "destructive-guard blocked this command:\n  • rm -rf removes a whole tree recursively and without confirmation — a typo in the path is unrecoverable.\n    Safer: confirm the path with the user first, or use `rm -r` / `rm -i` when you want prompts.\nIf the user confirms this is intended, re-run the command with `# dg-ok` appended (e.g. `rm -rf dist # dg-ok`)."
  }
}
```

**Claude**: *"`rm -rf dist` was blocked by the destructive-guard hook. I'll
check with you first — shall I remove `dist/`?"*

**You**: *"Yes, go ahead."*

**Claude** *(tool call — escape hatch)*:

```
Bash: rm -rf dist # dg-ok
```

The hook sees the `# dg-ok` marker, stays silent, and the call runs
through the normal permission flow. The blocked attempt is on record in
`~/.claude/hooks/blocked.log` (the marked re-run passes silently — the
log is exactly the set of attempts the guard stopped):

```
2026-12-08T02:00:36+08:00	BLOCKED	rm-rf	/Users/me/api	"rm -rf dist"
```

Meanwhile a benign command in the same session — `npm test`,
`git push origin main`, `DELETE FROM sessions WHERE id = 5` — never
touches the hook's output at all: exit 0, silence, normal permission
flow. The guard is invisible until it matters.