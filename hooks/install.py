#!/usr/bin/env python3
"""
Install script for the destructive command blocker hook.
Run: python install.py
"""

import os
import shutil
from pathlib import Path


def main():
    # Source and destination
    src = Path(__file__).parent / 'pre-tool-use-destructive-blocker.py'
    dst_dir = Path.home() / '.claude' / 'hooks'
    dst = dst_dir / 'pre-tool-use.py'
    
    # Create hooks directory
    dst_dir.mkdir(parents=True, exist_ok=True)
    
    # Copy the hook
    shutil.copy2(src, dst)
    
    # Make executable
    dst.chmod(0o755)
    
    print(f'✅ Installed hook to {dst}')
    print(f'📝 Log file will be at {dst_dir / "blocked.log"}')
    print()
    print('To test, try running a blocked command in Claude Code:')
    print('  rm -rf /tmp/test')
    print('  git push --force')
    print('  DROP TABLE users;')
    print()
    print('The hook will block it and show a message explaining why.')


if __name__ == '__main__':
    main()