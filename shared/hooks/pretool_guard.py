#!/usr/bin/env python3
"""
Claude Code PreToolUse Safety Hook

This module validates PreToolUse calls and blocks dangerous file operations
before execution to prevent system compromise.
"""
import json
import sys
import re
from typing import Dict, Any, Optional

class PreToolGuard:
    """
    Safety guard for Claude Code PreToolUse calls.
    
    Validates tool calls and blocks potentially dangerous operations.
    """
    
    def __init__(self):
        # Pattern for dangerous commands
        self.dangerous_patterns = [
            r'rm\s+-rf\s+/',
            r'chmod\s+777',
            r'(curl|wget).*\|\s*sh',
            r'dd\s+of=/dev/',
            r'mkfs',
            r':\(\)\s*\{\s*:\|\:&\s*\}',
            r'/etc/passwd',
            r'git\s+push'
        ]
    
    def is_dangerous(self, command: str) -> bool:
        """
        Check if a command contains dangerous patterns.
        
        Args:
            command: The command to validate
            
        Returns:
            bool: True if dangerous, False if safe
        """
        command_lower = command.lower()
        
        for pattern in self.dangerous_patterns:
            if re.search(pattern, command_lower, re.IGNORECASE):
                return True
        
        return False
    
    def validate_tool_call(self, tool_data: Dict[str, Any]) -> Optional[str]:
        """
        Validate a tool call and return error if dangerous.
        
        Args:
            tool_data: Tool data from stdin
            
        Returns:
            Optional error message, None if valid
        """
        try:
            tool_name = tool_data.get('tool_name', '')
            tool_input = tool_data.get('tool_input', {})
            
            # Check shell commands
            if tool_name == 'shell':
                command = tool_input.get('command', '')
                if self.is_dangerous(command):
                    return f"Blocked dangerous shell command: {command}"
            
            # Check file operations
            elif tool_name == 'file_write':
                file_path = tool_input.get('path', '')
                if '/etc/passwd' in file_path:
                    return f"Blocked dangerous file write to: {file_path}"
            
            # Add more tool validations as needed
            
            return None  # Valid tool call
            
        except Exception as e:
            return f"Validation error: {str(e)}"

def main():
    """
    Main function to read from stdin and validate tool calls.
    """
    try:
        # Read JSON input from stdin
        input_data = sys.stdin.read()
        tool_data = json.loads(input_data)
        
        # Validate the tool call
        guard = PreToolGuard()
        error = guard.validate_tool_call(tool_data)
        
        if error:
            # Block the tool call by returning an error
            print(json.dumps({"error": error, "blocked": True}))
            sys.exit(1)
        else:
            # Allow the tool call by passing it through
            print(json.dumps({"valid": True, "blocked": False}))
            sys.exit(0)
            
    except json.JSONDecodeError:
        print(json.dumps({"error": "Invalid JSON input", "blocked": True}))
        sys.exit(1)
    except Exception as e:
        print(json.dumps({"error": str(e), "blocked": True}))
        sys.exit(1)

if __name__ == "__main__":
    main()