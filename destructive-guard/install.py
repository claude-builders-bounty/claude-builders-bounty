"""Explicit installation only: merges settings and backs up an existing file."""
import json
import argparse
from pathlib import Path
import shutil
import sys
import time

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--config-dir', type=Path, default=Path.home() / '.claude')
root = parser.parse_args().config_dir.resolve()
settings = root / 'settings.json'
data = json.loads(settings.read_text(encoding='utf-8')) if settings.exists() else {}
target = root / 'hooks/destructive_guard.py'
entry = {'matcher': 'Bash', 'hooks': [{'type': 'command',
         'command': f'"{sys.executable}" "{target}"', 'timeout': 5}]}
hooks = data.setdefault('hooks', {}).setdefault('PreToolUse', [])
if entry not in hooks:
    hooks.append(entry)
root.mkdir(parents=True, exist_ok=True)
if settings.exists():
    shutil.copy2(settings, settings.with_name(f'settings.backup-{time.time_ns()}.json'))
target.parent.mkdir(parents=True, exist_ok=True)
shutil.copy2(Path(__file__).with_name('guard.py'), target)
settings.write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8')
print('Installed. Restart Claude Code to load the hook. Existing settings preserved.')
