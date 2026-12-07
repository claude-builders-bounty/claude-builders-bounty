import json
import shutil
import os
from pathlib import Path

os.umask(0o077)

home = Path.home() / ".claude"
hooks = home / "hooks"
hooks.mkdir(parents=True, exist_ok=True)

target = hooks / "apex_security_hook.py"
settings = home / "settings.json"

if target.exists():
    raise SystemExit("Existing hook preserved")

data = json.loads(settings.read_text()) if settings.exists() else {}

if settings.exists():
    backup = home / "settings.apex.backup.json"
    if backup.exists():
        raise SystemExit("Existing backup preserved")
    shutil.copy2(settings, backup)

data.setdefault("hooks", {}).setdefault(
    "PreToolUse", []
).append({
    "matcher": "Bash",
    "hooks": [{
        "type": "command",
        "command": 'python3 "$HOME/.claude/hooks/apex_security_hook.py"'
    }]
})

shutil.copy2(
    Path(__file__).with_name("pre_tool_use_hook.py"),
    target
)

target.chmod(0o700)

temporary = home / "settings.apex.tmp"

with temporary.open("x") as f:
    json.dump(data, f, indent=2)

temporary.replace(settings)

print("HOOK INSTALLED")
