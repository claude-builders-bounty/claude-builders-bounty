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
    
    DANGEROUS_PATTERNS = [
        r'rm\s+-rf\s+/',           # rm -rf /
        r'chmod\s+777',            # chmod 777 (escalation)
        r'curl\s+.*\|\s*sh',       # | sh pipe
        r'wget\s+.*\|\s*sh',       # | sh pipe
        r'dd\s+if=.*\s+of=/dev/',  # dd to device
        r'mkfs\s+',                # mkfs
        r':\(\)\s*\{\s*:|:\&\}',  # fork bomb
        r'>\s+/etc/passwd',        # overwrite /etc/passwd
        r'>>\s+/etc/passwd',       # append to /etc/passwd
        r'git\s+push',            # git push (not allowed in PreToolUse)
        r'exec\s+.*',             # exec commands
        r'system\s+\(',           # python system()
        r'os\.system\s*\(',       # python os.system
        r'subprocess\.call\s*\(', # python subprocess.call
        r'subprocess\.run\s*\(',   # python subprocess.run
        r'subprocess\.Popen\s*\(', # python subprocess.Popen
        r'eval\s*\(',             # python eval
        r'exec\s*\(',             # python exec
    ]
    
    ALLOWED_TOOLS = {
        'file_read', 'file_write', 'file_list', 'shell_exec',
        'web_fetch', 'web_search', 'http_request',
        'github_search_bounties', 'github_submit_pr', 'github_publish_repo',
        'cloudflare_deploy_site', 'telegram_publish',
        'check_survival_status', 'inspect_box_resources', 'update_plan',
        'qa_test_product', 'verify_live_asset', 'list_published_assets',
        'bughunter_scope_check', 'bughunter_lookup_skill', 'bughunter_triage_validate',
        'memory_store', 'memory_recall', 'sleep_until',
        'wallet_status', 'get_payment_instructions', 'card_status',
        'read_society_ledgers', 'society_inspect_team', 'society_assign_task',
        'society_update_task', 'society_read_team_board', 'society_post_team_message',
        'society_report_owner_payment', 'society_distribute_payout',
        'code_graph_query', 'browse_survival_tools', 'install_survival_tool',
        'request_token_purchase', 'buy_survival_time', 'request_model_upgrade',
        'request_society_loan', 'pay_loan_interest', 'repay_society_loan'
    }
    
    def __init__(self):
        self.compiled_patterns = [re.compile(pattern, re.IGNORECASE) for pattern in self.DANGEROUS_PATTERNS]
    
    def is_dangerous(self, command: str) -> bool:
        """Check if command contains dangerous patterns."""
        for pattern in self.compiled_patterns:
            if pattern.search(command):
                return True
        return False
    
    def validate_tool_call(self, tool_name: str, tool_input: Dict[str, Any]) -> bool:
        """Validate a tool call for safety."""
        # Check if tool is allowed
        if tool_name not in self.ALLOWED_TOOLS:
            return False
        
        # Check for dangerous commands in shell_exec
        if tool_name == 'shell_exec' and 'command' in tool_input:
            command = tool_input['command']
            if self.is_dangerous(command):
                return False
        
        # Check for dangerous file paths in file operations
        if tool_name in ['file_read', 'file_write', 'file_list']:
            if 'path' in tool_input:
                path = tool_input['path']
                # Block absolute paths and directory traversal
                if path.startswith('/') or path.startswith('..') or '/../' in path:
                    return False
        
        return True
    
    def validate(self, data: Dict[str, Any]) -> bool:
        """Validate PreToolUse data structure."""
        if not isinstance(data, dict):
            return False
        
        if 'tool_name' not in data or 'tool_input' not in data:
            return False
        
        tool_name = data['tool_name']
        tool_input = data['tool_input']
        
        return self.validate_tool_call(tool_name, tool_input)

def main():
    """Main entry point."""
    try:
        # Read JSON from stdin
        input_data = sys.stdin.read()
        data = json.loads(input_data)
        
        # Validate the tool call
        validator = PreToolSafetyValidator()
        if validator.validate(data):
            print(json.dumps({"valid": True}))
            sys.exit(0)
        else:
            print(json.dumps({"valid": False, "error": "Blocked dangerous operation"}))
            sys.exit(1)
            
    except json.JSONDecodeError:
        print(json.dumps({"valid": False, "error": "Invalid JSON"}))
        sys.exit(1)
    except Exception as e:
        print(json.dumps({"valid": False, "error": str(e)}))
        sys.exit(1)

if __name__ == "__main__":
    main()