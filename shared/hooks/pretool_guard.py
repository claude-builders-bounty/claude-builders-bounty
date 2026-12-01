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
    Validates PreToolUse calls to block dangerous file operations before execution.
    """
    
    def __init__(self):
        # Define dangerous patterns to block
        self.dangerous_patterns = [
            r'rm\s+-rf\s+/',  # Recursive delete root
            r'chmod\s+777',    # Dangerous permissions
            r'curl\s+.*\|\s*sh',  # Pipe to shell
            r'wget\s+.*\|\s*sh',  # Pipe to shell
            r'dd\s+.*=/dev/',  # Device writing
            r'mkfs',           # Filesystem creation
            r':\(\)\s*{\s*:|\s*:\&\s*}',  # Fork bomb
            r'/etc/passwd',    # Password file
            r'git\s+push',     # Git operations
            r'cat\s+.*>/etc/', # System config overwrite
            r'echo\s+.*>/etc/', # System config overwrite
        ]
    
    def is_dangerous(self, command: str) -> bool:
        """Check if command contains dangerous patterns."""
        for pattern in self.dangerous_patterns:
            if re.search(pattern, command, re.IGNORECASE):
                return True
        return False
    
    def validate_tool_call(self, tool_name: str, tool_input: Dict[str, Any]) -> bool:
        """
        Validate a tool call for safety.
        Returns True if safe, False if dangerous.
        """
        if tool_name == "shell_exec":
            command = tool_input.get("command", "")
            if self.is_dangerous(command):
                print(f"DANGEROUS COMMAND BLOCKED: {command}", file=sys.stderr)
                return False
        
        elif tool_name == "file_write":
            file_path = tool_input.get("path", "")
            # Check for dangerous file paths
            dangerous_paths = [
                "/etc/",
                "/bin/",
                "/usr/bin/",
                "/sbin/",
                "/usr/sbin/",
                "/var/",
                "/tmp/",
                "../..",
                "..",
                "/",
                "C:\\",
                "D:\\",
                "E:\\",
            ]
            for dangerous_path in dangerous_paths:
                if file_path.startswith(dangerous_path):
                    print(f"DANGEROUS FILE PATH BLOCKED: {file_path}", file=sys.stderr)
                    return False
        
        return True
    
    def validate_json_input(self, json_data: Dict[str, Any]) -> bool:
        """Validate JSON input structure."""
        required_fields = ["tool_name", "tool_input"]
        for field in required_fields:
            if field not in json_data:
                return False
        
        tool_name = json_data["tool_name"]
        tool_input = json_data["tool_input"]
        
        return self.validate_tool_call(tool_name, tool_input)

def main():
    """Main function to read from stdin and validate."""
    try:
        # Read JSON from stdin
        input_data = sys.stdin.read()
        if not input_data:
            print("ERROR: No input data", file=sys.stderr)
            sys.exit(1)
        
        # Parse JSON
        json_data = json.loads(input_data)
        
        # Validate the tool call
        validator = PreToolSafetyValidator()
        if validator.validate_json_input(json_data):
            # Tool call is safe, allow execution
            print("TOOL CALL ALLOWED", file=sys.stderr)
            sys.exit(0)
        else:
            # Tool call is dangerous, block execution
            print("TOOL CALL BLOCKED", file=sys.stderr)
            sys.exit(1)
    
    except json.JSONDecodeError as e:
        print(f"ERROR: Invalid JSON input: {e}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)

if __name__ == "__main__":
    main()