"""Produce a repeatable Unreleased section without replacing release notes."""
import argparse
import os
import re
import subprocess
import tempfile
from pathlib import Path

def git(*args):
    return subprocess.run(['git', *args], check=True, stdout=subprocess.PIPE).stdout

def category(subject):
    kind = re.split(r'[ (:/!]+', subject.lower(), 1)[0]
    if kind in {'feat', 'feature', 'add', 'added', 'new'}:
        return 'Added'
    if kind in {'fix', 'fixed', 'bugfix', 'hotfix', 'repair'}:
        return 'Fixed'
    if kind in {'remove', 'removed', 'drop', 'delete', 'rm'}:
        return 'Removed'
    return 'Changed'

def render():
    groups = {k: [] for k in ('Added','Fixed','Changed','Removed')}
    base = git('describe', '--tags', '--always', '--abbrev=0', 'HEAD').strip()
    # If no reachable tag exists, describe returns the commit itself.
    tags = git('tag', '--merged', 'HEAD').splitlines()
    revision = 'HEAD'
    if base in tags:
        ref = 'refs/tags/' + os.fsdecode(base) + '^{commit}'
        revision = git('rev-parse', '--verify', ref).decode().strip() + '..HEAD'
    records = git('log', '--no-merges', '-z', '--format=%h%x00%s', revision, '--')
    fields = records.decode('utf-8', 'replace').split('\0')
    for sha, subject in zip(fields[::2], fields[1::2]):
        title = re.sub(r'([\\`*_<>\[\]#&])', r'\\\1', subject or '(no subject)')
        groups[category(subject)].append(f'- {title} (`{sha}`)')
    lines = ['## [Unreleased]']
    for key, items in groups.items():
        if items:
            lines.extend(['', '### '+key, '', *items])
    if len(lines) == 1:
        lines.extend(['', 'No changes since the last tag.'])
    return '\n'.join(lines)+'\n'

def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--stdout', action='store_true')
    args = cli.parse_args()
    block = render()
    if args.stdout:
        print(block, end='')
        return
    path = Path('CHANGELOG.md')
    start, end = '<!-- ternletter:start -->', '<!-- ternletter:end -->'
    if path.is_symlink():
        cli.error('Refusing to replace a symbolic link')
    old = path.read_bytes().decode('utf8') if path.exists() else '# Changelog\n'
    newline = '\r\n' if '\r\n' in old else '\n'
    old = old.replace('\r\n', '\n')
    if start in old or end in old:
        if old.count(start)!=1 or old.count(end)!=1 or old.index(start)>old.index(end):
            cli.error('Invalid generated section markers')
        before, after = old.split(start)[0], old.split(end)[1]
    else:
        if re.search(r'(?im)^##\s+\[?unreleased\b',old):
            cli.error('Existing Unreleased section. Use --stdout and merge manually.')
        head, _, rest = old.partition('\n')
        before, after = (head+'\n\n','\n'+rest) if head.startswith('# ') else ('','\n'+old)
    with tempfile.NamedTemporaryFile('w',encoding='utf8',newline=newline,dir='.',delete=False) as out:
        out.write(before+start+'\n'+block+end+after)
    try:
        os.chmod(out.name, (path.stat().st_mode & 0o777) if path.exists() else 0o644)
        os.replace(out.name, path)
    finally:
        Path(out.name).unlink(missing_ok=True)

if __name__ == '__main__':
    try:
        main()
    except (subprocess.CalledProcessError, OSError) as error:
        raise SystemExit(f"Cannot generate changelog. {error}") from None
