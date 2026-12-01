#!/usr/bin/env python3
"""
Claude Code PreToolUse Safety Hook
Blocks dangerous file operations before execution
"""

import json
import sys
import re
from typing import Dict, Any, Optional

class PreToolGuard:
    """Safety hook for Claude Code PreToolUse validation"""
    
    def __init__(self):
        self.dangerous_patterns = [
            r'rm\s+-rf\s+/',  # rm -rf /
            r'chmod\s+777',   # chmod 777
            r'curl\s+.*\|.*sh',  # curl | sh
            r'wget\s+.*\|.*sh',  # wget | sh
            r'dd\s+of=/dev/',   # dd to device
            r'mkfs',          # filesystem creation
            r':\(\)\s*{\s*:\|\|:\&\}',  # fork bomb
            r'/etc/passwd',    # password file
            r'git\s+push',    # git push (dangerous in hooks)
        ]
        
    def is_dangerous(self, command: str) -> bool:
        """Check if command contains dangerous patterns"""
        for pattern in self.dangerous_patterns:
            if re.search(pattern, command, re.IGNORECASE):
                return True
        return False
    
    def validate_tool_use(self, tool_name: str, tool_input: Dict[str, Any]) -> bool:
        """Validate tool use before execution"""
        if tool_name == "shell_exec":
            command = tool_input.get("command", "")
            if self.is_dangerous(command):
                print(f"❌ BLOCKED: Dangerous command detected: {command}")
                return False
        
        return True

def main():
    """Main hook function"""
    # Read input from stdin
    input_data = sys.stdin.read()
    
    try:
        data = json.loads(input_data)
        tool_name = data.get("tool_name")
        tool_input = data.get("tool_input", {})
        
        # Initialize guard
        guard = PreToolGuard()
        
        # Validate tool use
        if guard.validate_tool_use(tool_name, tool_input):
            print(f"✅ ALLOWED: {tool_name} tool use validated")
            sys.exit(0)
        else:
            print(f"❌ BLOCKED: {tool_name} tool use rejected")
            sys.exit(1)
            
    except json.JSONDecodeError:
        print("❌ BLOCKED: Invalid JSON input")
        sys.exit(1)
    except Exception as e:
        print(f"❌ BLOCKED: Validation error: {str(e)}")
        sys.exit(1)

if __name__ == "__main__":
    main()