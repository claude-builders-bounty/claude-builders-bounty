import json
import re
import sys
import os
from pathlib import Path
from datetime import datetime, timezone

def inspect(cmd):
    rules = [
        (r"\brm\s+[^;&|\n]*(?:-rf|-fr|-r\s+-f|-f\s+-r)\b",
         "Forced recursive deletion"),
        (r"\bgit\s+push\b[^;&|\n]*--force\b",
         "Forced Git push"),
        (r"\bDROP\s+TABLE\b",
         "Destructive table removal"),
        (r"\bTRUNCATE\b",
         "Destructive table truncation")
    ]

    for pattern, reason in rules:
        if re.search(pattern, cmd, re.I):
            return reason

    for part in re.split(r"[;\n]", cmd):
        if re.search(r"\bDELETE\s+FROM\b", part, re.I):
            if not re.search(r"\bWHERE\b", part, re.I):
                return "DELETE without WHERE"

    return None

def main():
    try:
        data = json.load(sys.stdin)
        if data.get("tool_name") != "Bash":
            return 0

        cmd = data["tool_input"]["command"]
        reason = inspect(cmd)

    except (ValueError, KeyError, TypeError, AttributeError):
        print("Invalid hook input", file=sys.stderr)
        return 2

    if not reason:
        return 0

    directory = Path.home() / ".claude/hooks"
    directory.mkdir(parents=True, exist_ok=True)

    record = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "command": cmd,
        "project_path": data.get("cwd", os.getcwd()),
        "reason": reason
    }

    try:
        fd = os.open(
            directory / "blocked.log",
            os.O_WRONLY | os.O_CREAT |
            os.O_APPEND | os.O_NOFOLLOW,
            0o600
        )
        with os.fdopen(fd, "a") as f:
            f.write(json.dumps(record) + "\n")
    except OSError:
        print("Audit log unavailable", file=sys.stderr)

    print("BLOCKED: " + reason, file=sys.stderr)
    return 2

if __name__ == "__main__":
    sys.exit(main())
