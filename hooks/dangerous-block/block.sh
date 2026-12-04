#!/usr/bin/env bash
# dangerous-block: Pre-tool-use hook for Claude Code
# Blocks destructive bash commands before execution.
# Usage: Called by Claude Code via PreToolUse hook mechanism.

set -euo pipefail

LOGFILE="${HOME}/.claude/hooks/blocked.log"

# --- Read stdin (Claude Code sends JSON on stdin) ---
INPUT=$(cat)
COMMAND=$(echo "$INPUT" | python3 -c "import json,sys; d=json.load(sys.stdin); print(d.get('tool_input',{}).get('command',''))" 2>/dev/null || echo "")

if [[ -z "$COMMAND" ]]; then
  # No command found — allow (might be a different input format)
  echo '{"decision":"allow"}'
  exit 0
fi

# --- Blocked patterns: regex | human-readable reason ---
declare -A PATTERNS=(
  # Destructive file operations
  ["rm -rf (/|--all|~)"]="Destroys system or home directory"
  ["rm -rf \."]="Recursively removes current directory"
  ["> (/dev/[sh]d|/dev/nvme)"]="Overwrites disk device"
  ["dd if=.*(of=/dev/)"]="Raw disk overwrite (dd)"
  ["mkfs\."]="Formats/destroys filesystem"
  ["chmod -R (777|776|666)( /| /etc| /var| /usr)="]="Removes all permissions system-wide"
  
  # Database destruction
  ["DROP TABLE( IF EXISTS)? .*(;|$)"]="Drops database table"
  ["DROP DATABASE( IF EXISTS)? .*(;|$)"]="Drops entire database"
  ["TRUNCATE TABLE .*(;|$)"]="Truncates (empties) table"
  ["DELETE FROM \w+ *(;|$)"]="Deletes ALL rows (no WHERE clause)"
  
  # Git history rewrite
  ["git push( +)? --force"]="Force-push rewrites shared git history"
  ["git reset --hard HEAD~"]="Discards commits irreversibly"
  ["git branch -D "]="Force-deletes branch without merge"
  
  # Other dangerous
  [":(){ :|:& };:"]="Fork bomb (denial of service)"
  ["curl.*\| *bash"]="Downloads and executes remote code"
  ["wget.*\| *bash"]="Downloads and executes remote code"
  ["eval \$\(curl"]="Remote code injection via eval+curl"
  ["eval \$\(wget"]="Remote code injection via eval+wget"
  ["shutdown( -h|r| )now"]="Shuts down or reboots system immediately"
  ["reboot"]="Reboots system immediately"
  ["halt"]="Halts system immediately"
)

# --- Check each pattern ---
for pattern in "${!PATTERNS[@]}"; do
  if echo "$COMMAND" | grep -qiE "${pattern}"; then
    REASON="${PATTERNS[$pattern]}"
    
    # Log the attempt
    mkdir -p "$(dirname "$LOGFILE")"
    echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) | $(pwd) | ${COMMAND}" >> "$LOGFILE"
    
    # Return reject response
    python3 -c "
import json
print(json.dumps({
  'decision': 'reject',
  'reason': f'⛔ BLOCKED: ${REASON}\\n\\nCommand: ${COMMAND}\\n\\nIf you really need this, ask the user for explicit confirmation first.'
}))
"
    exit 0
  fi
done

# --- Allow ---
echo '{"decision":"allow"}'
