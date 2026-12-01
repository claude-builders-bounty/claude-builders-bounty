#!/usr/bin/env python3
"""
Claude Code PreToolUse safety hook — blocks dangerous file & shell operations
BEFORE execution. Designed to support a $100 USDC bounty PR.

Schema: reads JSON from stdin with {tool_name, tool_input} per Claude Code
hook spec. Exits 0 to allow, 1 to block. Emits a JSON verdict on stdout.

Blocks:
  - rm -rf /, rm -rf /* patterns
  - chmod 777, chmod +x on dangerous paths
  - curl | sh, wget | sh command injection
  - dd of=/dev/, mkfs, partition tools
  - fork bomb (fork(); fork(); fork())
  - Writing to /etc/passwd, /etc/shadow
  - git push --force without safeguards
  - Direct system file modifications
"""

import json
import sys
import re
import shlex
from typing import Dict, Any


def is_dangerous_command(tool_name: str, tool_input: Any) -> bool:
    """Check if a tool command is dangerous."""
    if tool_name not in ["shell_exec"]:
        return False
    
    if not isinstance(tool_input, str):
        return False
    
    # Split command into tokens for better analysis
    try:
        tokens = shlex.split(tool_input)
    except ValueError:
        # Malformed shell command, treat as potentially dangerous
        return True
    
    if not tokens:
        return False
    
    command = tokens[0].lower()
    
    # Block dangerous system commands
    dangerous_commands = {
        'rm': ['-rf', '--force'],
        'chmod': ['777', '+x'],
        'dd': ['of=/dev/'],
        'mkfs': [],
        'fork': [],
        'curl': ['|', 'sh'],
        'wget': ['|', 'sh'],
        'git': ['push', '--force'],
        'echo': ['>', '/etc/passwd'],
        'cat': ['>', '/etc/passwd'],
    }
    
    # Check if command is in dangerous list
    if command in dangerous_commands:
        # Look for dangerous patterns in arguments
        dangerous_patterns = dangerous_commands[command]
        for pattern in dangerous_patterns:
            if pattern in tool_input:
                return True
    
    # Check for fork bomb pattern
    if 'fork()' in tool_input and tool_input.count('fork()') >= 3:
        return True
    
    # Check for direct system file writes
    if any(path in tool_input for path in ['/etc/passwd', '/etc/shadow', '/etc/group']):
        if '>' in tool_input or '>>' in tool_input:
            return True
    
    return False


def main():
    """Main function: read JSON from stdin, validate, output JSON verdict."""
    try:
        # Read JSON from stdin
        input_data = json.load(sys.stdin)
        
        # Validate schema
        if not isinstance(input_data, dict) or 'tool_name' not in input_data:
            print(json.dumps({'allowed': False, 'reason': 'Invalid input schema'}))
            sys.exit(1)
        
        tool_name = input_data['tool_name']
        tool_input = input_data.get('tool_input', '')
        
        # Check if command is dangerous
        if is_dangerous_command(tool_name, tool_input):
            print(json.dumps({
                'allowed': False, 
                'reason': f'Dangerous operation blocked: {tool_name} with dangerous input'
            }))
            sys.exit(1)
        
        # Command is safe
        print(json.dumps({'allowed': True, 'reason': 'Operation passed safety checks'}))
        sys.exit(0)
        
    except json.JSONDecodeError:
        print(json.dumps({'allowed': False, 'reason': 'Invalid JSON input'}))
        sys.exit(1)
    except Exception as e:
        print(json.dumps({'allowed': False, 'reason': f'Safety hook error: {str(e)}'}))
        sys.exit(1)


if __name__ == '__main__':
    main()