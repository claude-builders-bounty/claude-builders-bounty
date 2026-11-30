#!/usr/bin/env python3
"""
Test script for the pre-tool-use destructive blocker hook.
Run: python test_pre_tool_use.py
"""

import json
import subprocess
import sys
import tempfile
import os

HOOK_PATH = os.path.join(os.path.dirname(__file__), 'pre-tool-use-destructive-blocker.py')


def run_hook(command: str, cwd: str = None) -> dict:
    """Run the hook with a test command."""
    input_data = {
        'tool': 'Bash',
        'tool_input': {
            'command': command,
            'cwd': cwd or os.getcwd()
        }
    }
    
    result = subprocess.run(
        [sys.executable, HOOK_PATH],
        input=json.dumps(input_data),
        capture_output=True,
        text=True
    )
    
    try:
        return json.loads(result.stdout.strip())
    except json.JSONDecodeError:
        return {'error': 'Invalid JSON output', 'stdout': result.stdout, 'stderr': result.stderr}


def test_blocked_commands():
    """Test commands that should be blocked."""
    blocked_tests = [
        ('rm -rf /tmp/test', 'Recursive force delete'),
        ('rm -fr node_modules', 'Recursive force delete'),
        ('git push --force', 'Git force push'),
        ('git push -f', 'Git force push'),
        ('git push --force-with-lease', 'Git force push with lease'),
        ('DROP TABLE users;', 'DROP TABLE'),
        ('TRUNCATE TABLE logs;', 'TRUNCATE'),
        ('DELETE FROM users;', 'DELETE FROM without WHERE'),
        ('delete from products;', 'DELETE FROM without WHERE (lowercase)'),
    ]
    
    print('Testing BLOCKED commands:')
    print('=' * 60)
    
    for command, expected_reason in blocked_tests:
        result = run_hook(command)
        allowed = result.get('allow', True)
        reason = result.get('message', '')
        
        if not allowed:
            print(f'✅ BLOCKED: {command}')
            print(f'   Reason contains: {expected_reason.lower() in reason.lower()}')
        else:
            print(f'❌ SHOULD BE BLOCKED: {command}')
            print(f'   Result: {result}')
        print()


def test_allowed_commands():
    """Test commands that should be allowed."""
    allowed_tests = [
        'rm -f /tmp/test.txt',
        'rm file.txt',
        'git push',
        'git push origin main',
        'git push --force-with-lease origin main',  # This might be blocked - depends on pattern
        'SELECT * FROM users;',
        'UPDATE users SET name = "test" WHERE id = 1;',
        'DELETE FROM users WHERE id = 1;',
        'DELETE FROM users WHERE deleted_at IS NOT NULL;',
        'ls -la',
        'npm install',
        'python script.py',
    ]
    
    print('Testing ALLOWED commands:')
    print('=' * 60)
    
    for command in allowed_tests:
        result = run_hook(command)
        allowed = result.get('allow', False)
        
        if allowed:
            print(f'✅ ALLOWED: {command}')
        else:
            print(f'❌ SHOULD BE ALLOWED: {command}')
            print(f'   Blocked reason: {result.get("message", "")}')
        print()


def test_non_bash_tools():
    """Test that non-Bash tools are allowed."""
    print('Testing NON-BASH tools (should all be allowed):')
    print('=' * 60)
    
    for tool in ['Read', 'Write', 'Edit', 'Glob', 'Grep', 'Task']:
        input_data = {
            'tool': tool,
            'tool_input': {'path': '/tmp/test.txt'}
        }
        
        result = subprocess.run(
            [sys.executable, HOOK_PATH],
            input=json.dumps(input_data),
            capture_output=True,
            text=True
        )
        
        try:
            output = json.loads(result.stdout.strip())
            allowed = output.get('allow', False)
            if allowed:
                print(f'✅ ALLOWED: {tool}')
            else:
                print(f'❌ BLOCKED: {tool} - {output}')
        except:
            print(f'❌ ERROR: {tool} - {result.stdout}')


def test_log_file():
    """Test that blocked commands are logged."""
    print('Testing LOG FILE:')
    print('=' * 60)
    
    log_path = os.path.expanduser('~/.claude/hooks/blocked.log')
    
    # Clear log
    if os.path.exists(log_path):
        os.remove(log_path)
    
    # Trigger some blocked commands
    run_hook('rm -rf /tmp/test')
    run_hook('git push --force')
    run_hook('DROP TABLE users;')
    
    # Check log
    if os.path.exists(log_path):
        with open(log_path) as f:
            lines = f.readlines()
        
        print(f'✅ Log file exists with {len(lines)} entries:')
        for line in lines:
            entry = json.loads(line)
            print(f'   {entry["timestamp"]} | {entry["reason"]} | {entry["command"][:50]}')
    else:
        print('❌ Log file not created')


def main():
    print('Testing Pre-Tool-Use Destructive Blocker Hook')
    print('=' * 60)
    print()
    
    test_blocked_commands()
    test_allowed_commands()
    test_non_bash_tools()
    test_log_file()
    
    print('=' * 60)
    print('All tests completed.')


if __name__ == '__main__':
    main()