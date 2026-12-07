#!/usr/bin/env python3
"""Install the hook into a project: .claude/hooks/ + .claude/settings.json.

Run from the project root:

    python3 install.py

or point it at a project explicitly:

    python3 install.py /path/to/project
"""

import argparse
import json
import shutil
import sys
from pathlib import Path

HOOK_NAME = "block_destructive_bash.py"


def _hook_command():
    """Use the interpreter running this installer, so Windows works too."""
    interpreter = Path(sys.executable)
    return f'"{interpreter}" "$CLAUDE_PROJECT_DIR/.claude/hooks/{HOOK_NAME}"'


def _load_settings(path):
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8") or "{}")
    except json.JSONDecodeError:
        print(f"{path} is not valid JSON — fix it and rerun.", file=sys.stderr)
        raise SystemExit(1)
    return data if isinstance(data, dict) else {}


def _pre_tool_use(settings):
    hooks = settings.get("hooks")
    if not isinstance(hooks, dict):
        hooks = {}
        settings["hooks"] = hooks
    groups = hooks.get("PreToolUse")
    if not isinstance(groups, list):
        groups = []
        hooks["PreToolUse"] = groups
    return groups


def _already_installed(groups, command):
    for group in groups:
        if not isinstance(group, dict) or group.get("matcher") != "Bash":
            continue
        entries = group.get("hooks")
        if isinstance(entries, list) and any(
            isinstance(entry, dict) and entry.get("command") == command
            for entry in entries
        ):
            return True
    return False


def install(project=None):
    project = Path(project or Path.cwd()).resolve()
    hooks_dir = project / ".claude" / "hooks"
    settings_path = project / ".claude" / "settings.json"

    hooks_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(Path(__file__).with_name(HOOK_NAME), hooks_dir / HOOK_NAME)

    settings = _load_settings(settings_path)
    groups = _pre_tool_use(settings)
    command = _hook_command()

    if _already_installed(groups, command):
        print("hook already installed")
    else:
        groups.append({"matcher": "Bash", "hooks": [{"type": "command", "command": command}]})
        settings_path.write_text(json.dumps(settings, indent=2) + "\n", encoding="utf-8")
        print(f"installed into {settings_path}")

    print("restart Claude Code to load the hook")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="Install the destructive-bash guard hook.")
    parser.add_argument("project", nargs="?", help="project root (default: current directory)")
    args = parser.parse_args(argv)
    return install(args.project)


if __name__ == "__main__":
    sys.exit(main())
