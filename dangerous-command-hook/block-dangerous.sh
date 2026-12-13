#!/usr/bin/env bash
#
# block-dangerous.sh — Claude Code pre-tool-use hook.
#
# Intercepts dangerous Bash commands before they run and denies them with a
# clear reason. Every blocked attempt is appended to blocked.log with a
# timestamp, the attempted command, and the project path.
#
# Blocks:
#   - rm -rf  / rm -fr / rm -r -f        (recursive forced deletion)
#   - DROP TABLE                          (SQL)
#   - TRUNCATE                            (SQL)
#   - DELETE FROM without a WHERE clause (SQL)
#   - git push --force                    (history rewrite)
#
# Safe commands pass through untouched (the hook exits 0 with no decision, so
# the normal permission flow applies).
#
# Requires: bash + grep/sed/date only (jq used automatically when available).

set -euo pipefail

HOOK_DIR="$HOME/.claude/hooks"
LOG_FILE="$HOOK_DIR/blocked.log"

# ---- Read hook input from stdin ---------------------------------------------
INPUT="$(cat)"

# Extract "command" and "cwd" from the hook JSON. Use jq when present;
# otherwise fall back to a regex extraction that covers the hook schema.
if command -v jq >/dev/null 2>&1; then
  COMMAND="$(printf '%s' "$INPUT" | jq -r '.tool_input.command // ""' 2>/dev/null || true)"
  CWD="$(printf '%s' "$INPUT" | jq -r '.cwd // ""' 2>/dev/null || true)"
else
  COMMAND="$(printf '%s' "$INPUT" | sed -n 's/.*"command"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' | head -n1)"
  CWD="$(printf '%s' "$INPUT" | sed -n 's/.*"cwd"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' | head -n1)"
fi

if [[ -z "$COMMAND" ]]; then
  # No command to inspect: let it pass through the normal flow.
  exit 0
fi

# ---- Deny helper -------------------------------------------------------------
deny() {
  local reason="$1"
  # Emit the deny decision as JSON (no jq dependency).
  printf '{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"deny","permissionDecisionReason":"%s"}}\n' "$reason"
  # Log the blocked attempt.
  mkdir -p "$HOOK_DIR"
  printf '[%s] BLOCKED | project: %s | command: %s\n' \
    "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "${CWD:-unknown}" "$COMMAND" >> "$LOG_FILE"
  exit 0
}

# ---- Pattern checks ----------------------------------------------------------
# Lowercased copy for case-insensitive SQL / flag matching.
LOWER="$(printf '%s' "$COMMAND" | tr '[:upper:]' '[:lower:]')"

# 1) rm -rf (also rm -fr, rm -r -f, rm -f -r, rm --recursive --force)
if printf '%s' "$LOWER" | grep -qE '(^|[[:space:];&|])rm[[:space:]]+(-[a-z]+[[:space:]]+)*-[a-z]*(rf|fr)[a-z]*([[:space:]]|$)' \
   || printf '%s' "$LOWER" | grep -qE '(^|[[:space:];&|])rm[[:space:]]+(-[a-z]+[[:space:]]+)*-[a-z]*r[a-z]*[[:space:]]+(-[a-z]+[[:space:]]+)*-[a-z]*f' \
   || printf '%s' "$LOWER" | grep -qE '(^|[[:space:];&|])rm[[:space:]]+(-[a-z]+[[:space:]]+)*-[a-z]*f[a-z]*[[:space:]]+(-[a-z]+[[:space:]]+)*-[a-z]*r' \
   || printf '%s' "$LOWER" | grep -qE 'rm[[:space:]]+--recursive[[:space:]]+--force' \
   || printf '%s' "$LOWER" | grep -qE 'rm[[:space:]]+--force[[:space:]]+--recursive'; then
  deny "Recursive forced deletion (rm -rf) blocked. Consider moving to trash or deleting specific files. Use 'rm -r <dir>' if you really intend recursion, or 'mv' to a backup location."
fi

# 2) DROP TABLE
if printf '%s' "$LOWER" | grep -qE '\bdrop[[:space:]]+table\b'; then
  deny "DROP TABLE blocked. This destroys a table and its data. Consider 'ALTER TABLE ... DROP COLUMN' for narrower changes, or take a backup/migration first."
fi

# 3) TRUNCATE
if printf '%s' "$LOWER" | grep -qE '\btruncate[[:space:]]+(table[[:space:]]+)?\b'; then
  deny "TRUNCATE blocked. This empties a table without deleting the schema. Consider a scoped 'DELETE FROM ... WHERE ...' or back up first."
fi

# 4) DELETE FROM without a WHERE clause
if printf '%s' "$LOWER" | grep -qE '\bdelete[[:space:]]+from\b' \
   && ! printf '%s' "$LOWER" | grep -qE '\bwhere\b'; then
  deny "DELETE FROM without WHERE blocked. This removes every row. Add a 'WHERE' clause to scope the deletion, or wrap it in a transaction."
fi

# 5) git push --force (also -f, --force-with-lease is allowed as a safer variant)
if printf '%s' "$LOWER" | grep -qE 'git[[:space:]]+push[[:space:]]+.*--force([^-]|$)' \
   || printf '%s' "$LOWER" | grep -qE 'git[[:space:]]+push[[:space:]]+(-[a-z]+[[:space:]]+)*-f([[:space:]]|$)'; then
  deny "git push --force blocked. This rewrites remote history and can discard teammates' commits. Consider 'git push --force-with-lease' (safer) or a normal push after reviewing."
fi

# ---- No dangerous pattern: allow normal flow ---------------------------------
exit 0
