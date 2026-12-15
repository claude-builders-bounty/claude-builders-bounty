import sys
import json
import re
import os
from datetime import datetime

DANGEROUS_PATTERNS = [
    r'\brm\s+-[rf]*r[rf]*\b',
    r'\bDROP\s+TABLE\b',
    r'\bgit\s+push\s+.*--force',
    r'\bTRUNCATE\b',
    r'\bDELETE\s+FROM\s+(?!.*\bWHERE\b)'
]

def is_dangerous(command):
    for pattern in DANGEROUS_PATTERNS:
        if re.search(pattern, command, re.IGNORECASE):
            return True
    return False

def log_blocked_attempt(command, project_path, log_path):
    os.makedirs(os.path.dirname(os.path.abspath(log_path)), exist_ok=True)
    log_entry = {
        "timestamp": datetime.utcnow().isoformat(),
        "command": command,
        "project_path": project_path
    }
    with open(log_path, "a") as f:
        f.write(json.dumps(log_entry) + "\n")

def main():
    try:
        input_data = json.load(sys.stdin)
    except Exception:
        sys.exit(0)

    tool_use = input_data.get("tool_use", {})
    if tool_use.get("name") != "bash":
        sys.exit(0)

    command = tool_use.get("input", {}).get("command", "")
    project_path = input_data.get("project_path", os.getcwd())

    if is_dangerous(command):
        log_path = os.path.expanduser("~/.claude/hooks/blocked.log")
        log_blocked_attempt(command, project_path, log_path)
        response = {
            "status": "blocked",
            "message": f"Blocked destructive command: '{command}'. This pattern is prohibited by safety policies."
        }
        print(json.dumps(response))
        sys.exit(0)

    print(json.dumps({"status": "allowed"}))
    sys.exit(0)

if __name__ == '__main__':
    main()