"""Generate release notes from local Git history; no network or dependencies."""
from __future__ import annotations
import argparse
from collections import OrderedDict
from datetime import date
from pathlib import Path
import re
import subprocess
import sys


def git(repo: Path, *args: str) -> str:
    p = subprocess.run(['git', '-C', str(repo), *args], capture_output=True,
                       encoding='utf-8', errors='replace', check=False)
    if p.returncode:
        raise ValueError(p.stderr.strip() or 'Git command failed')
    return p.stdout


def category(subject: str, body: str = '') -> str:
    match = re.match(r'([a-z]+)(?:\([^)]*\))?!?:\s*(.*)', subject, re.I)
    kind, text = (match.group(1).lower(), match.group(2)) if match else ('', subject)
    if kind in ('remove', 'removed') or re.match(r'(remove|delete|drop)\b', text, re.I):
        return 'Removed'
    if kind in ('fix', 'bugfix', 'revert'):
        return 'Fixed'
    if kind in ('feat', 'add'):
        return 'Added'
    return 'Changed'


def escape(text: str) -> str:
    # Prevent subjects from inserting markup, links, or additional list items.
    return re.sub(r'([\\`*_{}\[\]<>])', r'\\\1', ' '.join(text.split()))


def generate(repo: Path, release: str = 'Unreleased', day: str | None = None) -> str:
    git(repo, 'rev-parse', '--verify', 'HEAD')
    try:
        tag = git(repo, 'describe', '--tags', '--abbrev=0', 'HEAD').strip()
        base = git(repo, 'rev-parse', '--verify', tag + '^{commit}').strip()
        revision = base + '..HEAD'
    except ValueError:
        tag, revision = None, 'HEAD'
    raw = git(repo, 'log', '--reverse', '--format=%H%x00%s%x00%b%x00', revision, '--')
    fields = raw.split('\0')
    groups = OrderedDict((key, []) for key in ('Added', 'Fixed', 'Changed', 'Removed'))
    for i in range(0, len(fields) - 2, 3):
        sha, subject, body = fields[i].strip(), fields[i+1], fields[i+2]
        if not sha:
            continue
        breaking = bool(re.match(r'\w+(?:\([^)]*\))?!:', subject) or 'BREAKING CHANGE:' in body)
        groups[category(subject, body)].append(
            f'- {"**BREAKING** " if breaking else ""}{escape(subject)} (`{sha[:10]}`)')
    lines = ['# Changelog', '', f'## {escape(release)} — {day or date.today().isoformat()}', '',
             f'Changes since {escape(tag) if tag else "the beginning of history"}.', '']
    for heading, entries in groups.items():
        lines.extend([f'### {heading}', '', *(entries or ['- No changes.']), ''])
    return '\n'.join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', type=Path, default=Path.cwd())
    parser.add_argument('--output', type=Path, default=Path('CHANGELOG.md'))
    parser.add_argument('--release', default='Unreleased')
    parser.add_argument('--force', action='store_true', help='Explicitly replace an existing output')
    args = parser.parse_args()
    try:
        content = generate(args.repo.resolve(), args.release)
        with args.output.open('w' if args.force else 'x', encoding='utf-8', newline='\n') as f:
            f.write(content)
    except (OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
