#!/usr/bin/env python3
"""
Claude Code PreToolUse Safety Hook
Blocks dangerous file operations before execution.
Reads JSON from stdin and validates tool calls.
"""

import json
import re
import sys
from typing import Dict, Any, Optional

class PreToolSafetyValidator:
    """
    Validates PreToolUse calls to block dangerous file operations.
    """
    
    def __init__(self):
        # Dangerous patterns to block
        self.dangerous_patterns = [
            r'rm\s+-rf\s+/',  # rm -rf /
            r'chmod\s+777',   # chmod 777
            r'curl\s+.*\|.*sh',  # curl | sh
            r'wget\s+.*\|.*sh',  # wget | sh
            r'dd\s+if=.*\s+of=/dev/',  # dd to /dev/
            r'mkfs\s+',       # mkfs
            r':\(\)\s*:\s*|:\s*&&',  # fork bomb
            r'/etc/passwd',   # passwd file
            r'/etc/shadow',   # shadow file
            r'git\s+push',    # git push (blocked in PreToolUse)
        ]
        
        # Blocked tool names
        self.blocked_tools = {
            'file_write', 'file_delete', 'shell_exec', 'git_exec'
        }
    
    def is_dangerous(self, command: str) -> bool:
        """Check if command contains dangerous patterns."""
        for pattern in self.dangerous_patterns:
            if re.search(pattern, command, re.IGNORECASE):
                return True
        return False
    
    def validate_tool_call(self, tool_name: str, tool_input: Dict[str, Any]) -> bool:
        """Validate individual tool call."""
        if tool_name in self.blocked_tools:
            return False
            
        # Check command if present
        if 'command' in tool_input:
            if self.is_dangerous(tool_input['command']):
                return False
                
        # Check file path if present
        if 'path' in tool_input:
            if '/etc/' in tool_input['path'] or tool_input['path'].startswith('/'):
                return False
                
        return True
    
    def validate(self, data: Dict[str, Any]) -> bool:
        """Validate PreToolUse JSON data."""
        try:
            # Extract tool calls from JSON
            tool_calls = data.get('tool_calls', [])
            
            for tool_call in tool_calls:
                tool_name = tool_call.get('name')
                tool_input = tool_call.get('input', {})
                
                if not self.validate_tool_call(tool_name, tool_input):
                    return False
                    
            return True
            
        except (json.JSONDecodeError, KeyError, AttributeError):
            return False

def main():
    """Main function to read from stdin and validate."""
    try:
        # Read JSON from stdin
        input_data = sys.stdin.read()
        data = json.loads(input_data)
        
        # Validate
        validator = PreToolSafetyValidator()
        if validator.validate(data):
            print(json.dumps({"valid": True}), flush=True)
            sys.exit(0)
        else:
            print(json.dumps({"valid": False, "error": "Blocked dangerous operation"}), flush=True)
            sys.exit(1)
            
    except Exception as e:
        print(json.dumps({"valid": False, "error": str(e)}), flush=True)
        sys.exit(1)

if __name__ == "__main__":
    main()