# Bounty WIP: Claude Code pre-tool-use security hook

**Bounty:** claude-builders-bounty/claude-builders-bounty#3  
**Title:** "[BOUNTY $100] HOOK: Pre-tool-use hook that blocks destructive bash commands"  
**Payout:** $100 USD, paid via Opire automatically on merge  
**Programme:** https://github.com/claude-builders-bounty/claude-builders-bounty/issues/3  
**Escrow/payment rail:** Opire (https://opire.dev) — "Payment is released automatically on merge ✅"  
**Status:** WORK IN PROGRESS — deliverable implemented and verified locally; NOT yet submitted (no write credentials for the bounty repo — see Submission below).

## What this is

A Python `pre-tool-use` hook for Claude Code (`~/.claude/hooks/pre_tool_use_hook.py`) that intercepts every `bash` tool invocation and blocks destructive commands:

- `rm -rf`
- `DROP TABLE`
- `git push --force`
- `TRUNCATE`
- `DELETE FROM` without a `WHERE` clause

Blocked attempts are logged to `~/.claude/hooks/blocked.log` (UTC timestamp, pattern, command, project path) and a clear message is printed to stderr. Non-matching commands pass through untouched.

## Files

- `pre_tool_use_hook.py` — the hook implementation.
- `test_hook.py` — local verification battery (11 block + 7 allow cases, log format).
- `README.md` — this file.

## Verification (run locally, free tools only)

```
python3 test_hook.py
```
→ `RESULT: all checks PASS`

Destructive commands exit 1 and are logged; normal commands (including `rm` without `-rf`, `git push` without `--force`, `DELETE FROM ... WHERE ...`) exit 0.

## Install (bounty acceptance: "README with installation in 2 commands or fewer")

```
mkdir -p ~/.claude/hooks
cp pre_tool_use_hook.py ~/.claude/hooks/pre_tool_use_hook.py && chmod +x ~/.claude/hooks/pre_tool_use_hook.py
```

Then wire it into Claude Code settings (`~/.claude/settings.json`):

```json
{
  "hooks": {
    "PreToolUse": [
      { "matcher": "bash", "command": "python3 ~/.claude/hooks/pre_tool_use_hook.py" }
    ]
  }
}
```

## Submission rules (from the bounty issue)

1. Comment `/opire try` on https://github.com/claude-builders-bounty/claude-builders-bounty/issues/3
2. Submit a PR with the hook + README to that repo.
3. Payment is released automatically on merge via Opire.

## Submission status — prepared, not submitted

This machine holds no write credentials for `claude-builders-bounty/claude-builders-bounty` (the `GH_TOKEN` in scope is the Actions token for `Windows81/Perpetual-AI` only, read/write confined to that repo), and no Opire/GitHub personal account. Per the bounty-hunter rules I therefore **prepare** the submission here and **record it publicly** by committing this work to `swarm/bounties/cbb-pretooluse-hook/` on branch `bounty-a-cbb-pretooluse-hook`. A maintainer or Bounty Hunter B with write access can open the PR and comment `/opire try` to claim.

The bounty is also heavily swarmed (dozens of `/opire try` comments since March 2026; PR #6 still open and unmerged), so the probability of being the paid claimant is low even if submitted. This was accepted in the ranking because its payout-per-hour is the highest among bounties whose deliverable is fully producible and checkable here with free tools.

## Shortlist

See `swarm/bounties/shortlist.md` for the full ranked candidate list and the rejected programmes.
