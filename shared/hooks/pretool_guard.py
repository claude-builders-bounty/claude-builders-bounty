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
            # File system destruction
            r'rm\s+-rf\s+/',
            r'rm\s+-rf\s+\*',
            r'rm\s+-rf\s+\.\.',
            r'chmod\s+777',
            
            # Dangerous system commands
            r':\(\)\s*:\|:\&\;',
            r':\(\)\s*\{\s*:\|:\&\;\}\s*;',
            
            # Dangerous pipe operations
            r'curl\s+.*\|\s*sh',
            r'wget\s+.*\|\s*sh',
            r'curl\s+.*\|\s*bash',
            
            # Dangerous device operations
            r'dd\s+if=.*\s+of=/dev/',
            r'mkfs\.',
            r'fdisk\s+-s',
            
            # Password file manipulation
            r'>\s+/etc/passwd',
            r'echo\s+.*>\s+/etc/passwd',
            
            # Git operations that could be dangerous
            r'git\s+push\s+.*:\s*main',
            r'git\s+push\s+.*:\s*master',
        ]
    
    def is_dangerous(self, command: str) -> bool:
        """Check if command contains dangerous patterns"""
        if not command:
            return False
            
        command_lower = command.lower()
        
        for pattern in self.dangerous_patterns:
            if re.search(pattern, command_lower):
                return True
                
        return False
    
    def validate_tool_use(self, tool_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Validate PreToolUse data and block dangerous operations
        
        Args:
            tool_data: JSON data from stdin containing tool information
            
        Returns:
            Dictionary with validation result
        """
        try:
            # Parse input data
            tool_name = tool_data.get('tool_name', '')
            tool_input = tool_data.get('tool_input', {})
            
            # Handle different tool types
            if tool_name == 'shell_exec':
                command = tool_input.get('command', '')
                if self.is_dangerous(command):
                    return {
                        'allowed': False,
                        'reason': f'DANGEROUS_COMMAND_BLOCKED: {command[:50]}...',
                        'tool_name': tool_name,
                        'blocked_patterns': [p for p in self.dangerous_patterns if re.search(p, command.lower())]
                    }
            
            elif tool_name == 'file_write':
                file_path = tool_input.get('path', '')
                content = tool_input.get('content', '')
                
                # Check for dangerous file paths
                if any(dangerous in file_path.lower() for dangerous in ['/etc/', '/usr/', '/bin/', '/sbin/', '/sys/', '/proc/']):
                    return {
                        'allowed': False,
                        'reason': f'DANGEROUS_FILE_PATH: {file_path}',
                        'tool_name': tool_name
                    }
                
                # Check for dangerous content
                if self.is_dangerous(content):
                    return {
                        'allowed': False,
                        'reason': 'DANGEROUS_CONTENT_IN_FILE_WRITE',
                        'tool_name': tool_name
                    }
            
            elif tool_name == 'file_read':
                file_path = tool_input.get('path', '')
                
                # Block reading sensitive files
                sensitive_paths = [
                    '/etc/passwd', '/etc/shadow', '/etc/hosts',
                    '/root/.ssh/', '/home/.ssh/', '/var/log/auth.log'
                ]
                
                if any(sensitive in file_path for sensitive in sensitive_paths):
                    return {
                        'allowed': False,
                        'reason': f'SENSITIVE_FILE_ACCESS_BLOCKED: {file_path}',
                        'tool_name': tool_name
                    }
            
            # If no dangerous patterns found, allow the operation
            return {
                'allowed': True,
                'reason': 'SAFE_OPERATION',
                'tool_name': tool_name
            }
            
        except Exception as e:
            return {
                'allowed': False,
                'reason': f'VALIDATION_ERROR: {str(e)}',
                'tool_name': tool_name
            }

def main():
    """Main function to read from stdin and validate"""
    try:
        # Read JSON input from stdin
        input_data = json.loads(sys.stdin.read())
        
        # Create validator and validate
        validator = PreToolGuard()
        result = validator.validate_tool_use(input_data)
        
        # Output result as JSON
        print(json.dumps(result))
        
    except json.JSONDecodeError:
        print(json.dumps({
            'allowed': False,
            'reason': 'INVALID_JSON_INPUT',
            'tool_name': 'unknown'
        }))
    except Exception as e:
        print(json.dumps({
            'allowed': False,
            'reason': f'FATAL_ERROR: {str(e)}',
            'tool_name': 'unknown'
        }))

if __name__ == '__main__':
    main()