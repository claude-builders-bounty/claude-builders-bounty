#!/usr/bin/env python3
"""Claude Code pre-tool-use hook: blocks destructive bash commands.

Blocks: rm -rf, DROP TABLE, git push --force, TRUNCATE, DELETE FROM without WHERE.
Logs blocked attempts to ~/.claude/hooks/blocked.log.
"""

import json
import os
import re
import sys
from datetime import datetime

BLOCKED_LOG = os.path.expanduser("~/.claude/hooks/blocked.log")

DANGEROUS_PATTERNS = [
    (r'\brm\s+-rf\b', 'rm -rf (recursive force delete)'),
    (r'\bDROP\s+TABLE\b', 'DROP TABLE (database table deletion)'),
    (r'\bgit\s+push\s+--force\b', 'git push --force (force push)'),
    (r'\bTRUNCATE\b', 'TRUNCATE (table truncation)'),
    (r'\bDELETE\s+FROM\b(?![\s\S]*\bWHERE\b)', 'DELETE FROM without WHERE (unconditional delete)'),
]

def log_blocked(command, reason):
    os.makedirs(os.path.dirname(BLOCKED_LOG), exist_ok=True)
    with open(BLOCKED_LOG, 'a') as f:
        f.write(f"{datetime.now().isoformat()} | BLOCKED | {reason} | {command}\n")

def check_command(command):
    for pattern, reason in DANGEROUS_PATTERNS:
        if re.search(pattern, command, re.IGNORECASE):
            return reason
    return None

def main():
    # Read tool input from stdin (Claude Code hook format)
    try:
        input_data = json.load(sys.stdin)
    except json.JSONDecodeError:
        # If no JSON input, check command line args
        if len(sys.argv) > 1:
            command = ' '.join(sys.argv[1:])
        else:
            print(json.dumps({"decision": "approve"}))
            return
    else:
        command = input_data.get('tool_input', {}).get('command', '')
        if not command:
            command = input_data.get('command', '')

    reason = check_command(command)
    if reason:
        log_blocked(command, reason)
        print(json.dumps({
            "decision": "block",
            "reason": f"Blocked: {reason}"
        }))
    else:
        print(json.dumps({"decision": "approve"}))

if __name__ == '__main__':
    main()
