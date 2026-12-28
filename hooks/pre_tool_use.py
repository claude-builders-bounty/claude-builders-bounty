#!/usr/bin/env python3
import datetime, json, os, re, sys
from pathlib import Path

PATTERNS = [
    ("rm_rf", re.compile(r"(^|\s|;|&|\|)rm\s+(-[a-zA-Z]*r[a-zA-Z]*f|-[a-zA-Z]*f[a-zA-Z]*r)\b", re.IGNORECASE)),
    ("drop_table", re.compile(r"\bDROP\s+TABLE\b", re.IGNORECASE)),
    ("git_push_force", re.compile(r"\bgit\s+push\s+.*(--force|-f\b)", re.IGNORECASE)),
    ("truncate", re.compile(r"\bTRUNCATE\b", re.IGNORECASE)),
    ("delete_without_where", re.compile(r"\bDELETE\s+FROM\s+[a-zA-Z0-9_.\"\-]+(?![\s\S]*\bWHERE\b)", re.IGNORECASE)),
]

def main() -> int:
    raw = sys.stdin.read()
    if not raw.strip():
        return 0
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return 0
    cmd = str(data.get("command") or data.get("tool_input", {}).get("command") or "")
    if not cmd:
        return 0
    project_path = str(data.get("project_path") or data.get("cwd") or os.getcwd())
    matched = [name for name, pat in PATTERNS if pat.search(cmd)]
    if not matched:
        return 0
    log_path = Path.home() / ".claude" / "hooks" / "blocked.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    entry = {
        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "command": cmd,
        "project_path": project_path,
        "matched": matched,
    }
    with log_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    sys.stderr.write(f"BLOCKED destructive command ({', '.join(matched)}): {cmd}\n")
    return 2

if __name__ == "__main__":
    raise SystemExit(main())
