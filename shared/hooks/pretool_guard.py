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
    """PreToolUse safety hook for Claude Code"""
    
    def __init__(self):
        # Dangerous patterns to block
        self.blocked_patterns = [
            r'rm\s+-rf\s+/',  # Recursive delete root
            r'chmod\s+777',   # Dangerous permissions
            r'curl\s+.*\|.*sh',  # Pipe to shell
            r'wget\s+.*\|.*sh',  # Pipe to shell
            r'dd\s+of=/dev/',  # Device writing
            r'mkfs',          # Filesystem creation
            r':\(\)\s*\{\s*:\|\|:\s*\}',  # Fork bomb
            r'>/etc/passwd',  # Overwrite system files
            r'git\s+push.*--force',  # Force push
            r'echo.*>>/etc/passwd',  # Append to system files
            r'python.*-c.*exec',  # Python exec injection
            r'python.*-c.*eval',  # Python eval injection
        ]
        
    def is_dangerous(self, tool_name: str, tool_input: Dict[str, Any]) -> bool:
        """Check if tool operation is dangerous"""
        if tool_name not in ['file_write', 'shell_exec', 'file_delete']:
            return False
            
        # Check file operations
        if tool_name == 'file_write':
            file_path = tool_input.get('path', '')
            content = tool_input.get('content', '')
            
            # Check file path
            if any(pattern in file_path for pattern in ['/etc/', '/usr/', '/bin/', '/sbin/']):
                return True
                
            # Check content for dangerous patterns
            for pattern in self.blocked_patterns:
                if re.search(pattern, content, re.IGNORECASE):
                    return True
                    
        # Check shell commands
        elif tool_name == 'shell_exec':
            command = tool_input.get('command', '')
            for pattern in self.blocked_patterns:
                if re.search(pattern, command, re.IGNORECASE):
                    return True
                    
        # Check file deletions
        elif tool_name == 'file_delete':
            file_path = tool_input.get('path', '')
            if '/etc/' in file_path or '/usr/' in file_path or '/bin/' in file_path:
                return True
                
        return False
        
    def validate_input(self, data: Dict[str, Any]) -> Optional[str]:
        """Validate input from Claude Code hook format"""
        if not isinstance(data, dict):
            return "Invalid input format: expected dictionary"
            
        required_fields = ['tool_name', 'tool_input']
        for field in required_fields:
            if field not in data:
                return f"Missing required field: {field}"
                
        return None
        
    def process(self) -> bool:
        """Process stdin and return True if operation is safe"""
        try:
            # Read JSON from stdin
            input_data = json.load(sys.stdin)
            
            # Validate input
            error = self.validate_input(input_data)
            if error:
                print(f"ValidationError: {error}", file=sys.stderr)
                return False
                
            tool_name = input_data['tool_name']
            tool_input = input_data['tool_input']
            
            # Check if operation is dangerous
            if self.is_dangerous(tool_name, tool_input):
                print(f"BLOCKED: Dangerous {tool_name} operation detected", file=sys.stderr)
                print(f"Tool: {tool_name}", file=sys.stderr)
                print(f"Input: {tool_input}", file=sys.stderr)
                return False
                
            return True
            
        except json.JSONDecodeError:
            print("JSONDecodeError: Invalid JSON input", file=sys.stderr)
            return False
        except Exception as e:
            print(f"Unexpected error: {str(e)}", file=sys.stderr)
            return False

def main():
    """Main entry point"""
    guard = PreToolGuard()
    
    # Process and return result
    if guard.process():
        # Operation is safe, allow execution
        sys.exit(0)
    else:
        # Operation is dangerous, block execution
        sys.exit(1)

if __name__ == "__main__":
    main()