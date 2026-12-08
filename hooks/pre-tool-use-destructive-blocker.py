#!/usr/bin/env python3
"""
Claude Code Pre-Tool-Use Hook: Block Destructive Bash Commands

This hook intercepts bash commands before execution and blocks dangerous patterns:
- rm -rf (recursive force delete)
- DROP TABLE (SQL)
- git push --force (force push)
- TRUNCATE (SQL)
- DELETE FROM without WHERE clause (SQL)

Logs every blocked attempt to ~/.claude/hooks/blocked.log with:
- timestamp
- attempted command
- project path

Displays a clear message to Claude explaining why the command was blocked.

Installation (2 commands):
1. mkdir -p ~/.claude/hooks
2. cp pre-tool-use-destructive-blocker.py ~/.claude/hooks/pre-tool-use.py && chmod +x ~/.claude/hooks/pre-tool-use.py

Or via pip:
pip install claude-code-destructive-blocker
"""

import json
import sys
import os
import re
from datetime import datetime
from pathlib import Path

# Patterns to block
BLOCK_PATTERNS = [
    # rm -rf variants
    (r'\brm\s+.*-rf\b', 'Recursive force delete (rm -rf)'),
    (r'\brm\s+.*-fr\b', 'Recursive force delete (rm -fr)'),
    (r'\brm\s+-rf\s+/', 'Recursive force delete on root'),
    
    # SQL DROP TABLE
    (r'\bDROP\s+TABLE\b', 'DROP TABLE statement (SQL)', re.IGNORECASE),
    
    # git push --force variants (order matters: more specific first)
    (r'\bgit\s+push\b.*--force-with-lease\b', 'Git force push with lease'),
    (r'\bgit\s+push\b.*\s--force\b', 'Git force push (--force)'),
    (r'\bgit\s+push\b.*\s-f\b', 'Git force push (-f)'),
    
    # SQL TRUNCATE
    (r'\bTRUNCATE\s+(TABLE\s+)?\w+', 'TRUNCATE statement (SQL)', re.IGNORECASE),
    
    # SQL DELETE FROM without WHERE
    (r'\bDELETE\s+FROM\s+\w+\s*(?:;|$)', 'DELETE FROM without WHERE clause (SQL)', re.IGNORECASE),
    (r'\bDELETE\s+FROM\s+\w+\s+WHERE\s+1\s*=\s*1', 'DELETE FROM with tautology WHERE (effectively no filter)', re.IGNORECASE),
]

# Compile patterns
COMPILED_PATTERNS = []
for pattern in BLOCK_PATTERNS:
    if len(pattern) == 3:
        COMPILED_PATTERNS.append((re.compile(pattern[0], pattern[2]), pattern[1]))
    else:
        COMPILED_PATTERNS.append((re.compile(pattern[0]), pattern[1]))


def get_log_path():
    """Get the path to the blocked commands log file."""
    log_dir = Path.home() / '.claude' / 'hooks'
    log_dir.mkdir(parents=True, exist_ok=True)
    return log_dir / 'blocked.log'


def log_blocked_attempt(command: str, project_path: str, reason: str):
    """Log a blocked attempt to the log file."""
    log_path = get_log_path()
    timestamp = datetime.now().isoformat()
    log_entry = {
        'timestamp': timestamp,
        'command': command,
        'project_path': project_path,
        'reason': reason
    }
    
    # Append to log file (JSONL format)
    with open(log_path, 'a') as f:
        f.write(json.dumps(log_entry) + '\n')


def check_command(command: str) -> tuple[bool, str]:
    """
    Check if a command matches any blocked pattern.
    Returns (is_blocked, reason)
    """
    for pattern, reason in COMPILED_PATTERNS:
        if pattern.search(command):
            return True, reason
    return False, ''


def main():
    """Main hook entry point."""
    # Read the hook input from stdin
    try:
        input_data = json.load(sys.stdin)
    except json.JSONDecodeError:
        # Not a valid JSON input, allow the command
        print(json.dumps({'allow': True}))
        return
    
    # Extract command info
    tool_name = input_data.get('tool', '')
    tool_input = input_data.get('tool_input', {})
    
    # Only intercept Bash tool
    if tool_name != 'Bash':
        print(json.dumps({'allow': True}))
        return
    
    command = tool_input.get('command', '')
    project_path = tool_input.get('cwd', os.getcwd())
    
    # Check if command is blocked
    is_blocked, reason = check_command(command)
    
    if is_blocked:
        # Log the blocked attempt
        log_blocked_attempt(command, project_path, reason)
        
        # Return blocking response with explanation
        response = {
            'allow': False,
            'message': f'🚫 BLOCKED: {reason}\n\nCommand: {command}\n\nThis command was blocked because it matches a dangerous pattern that could cause data loss or unintended changes. If you are certain this command is safe, please rephrase it or use a more specific alternative.'
        }
        print(json.dumps(response))
    else:
        # Allow the command
        print(json.dumps({'allow': True}))


if __name__ == '__main__':
    main()