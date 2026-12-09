#!/usr/bin/env python3
"""Merge this hook into Claude Code settings without replacing existing settings."""
import json
import sys
from pathlib import Path

SETTINGS_FILE = Path.home() / ".claude" / "settings.json"
HOOK_COMMAND = "python3 $HOME/.claude/hooks/block_destructive.py"
HOOK_ENTRY = {
    "matcher": "Bash",
    "hooks": [{"type": "command", "command": HOOK_COMMAND}],
}


def main() -> int:
    SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
    if SETTINGS_FILE.exists():
        try:
            settings = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            print(f"Refusing to modify {SETTINGS_FILE}: {error}", file=sys.stderr)
            return 1
    else:
        settings = {}

    if not isinstance(settings, dict):
        print(f"Refusing to modify {SETTINGS_FILE}: the JSON root must be an object.", file=sys.stderr)
        return 1

    hooks = settings.setdefault("hooks", {})
    if not isinstance(hooks, dict):
        print(f"Refusing to modify {SETTINGS_FILE}: 'hooks' must be an object.", file=sys.stderr)
        return 1

    pre_tool_use = hooks.setdefault("PreToolUse", [])
    if not isinstance(pre_tool_use, list):
        print(f"Refusing to modify {SETTINGS_FILE}: 'hooks.PreToolUse' must be a list.", file=sys.stderr)
        return 1

    if HOOK_ENTRY not in pre_tool_use:
        pre_tool_use.append(HOOK_ENTRY)

    temporary_file = SETTINGS_FILE.with_suffix(SETTINGS_FILE.suffix + ".tmp")
    try:
        temporary_file.write_text(json.dumps(settings, indent=2) + "\n", encoding="utf-8")
        temporary_file.replace(SETTINGS_FILE)
    except OSError as error:
        try:
            temporary_file.unlink(missing_ok=True)
        except OSError:
            pass
        print(f"Could not update {SETTINGS_FILE}: {error}", file=sys.stderr)
        return 1

    print(f"Installed Bash guard in {SETTINGS_FILE}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
