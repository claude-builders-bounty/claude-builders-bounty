"""Generate the unreleased part of a Markdown changelog from Git history."""
import argparse
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile

START = '<!-- changelog-generator:start -->'
END = '<!-- changelog-generator:end -->'
CATEGORIES = {
    'feat': 'Added', 'add': 'Added', 'fix': 'Fixed', 'bugfix': 'Fixed',
    'remove': 'Removed', 'delete': 'Removed', 'drop': 'Removed', 'revert': 'Removed',
}


def git(*args):
    return subprocess.run(['git', *args], check=True, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE).stdout.decode('utf-8', 'replace').rstrip('\n')


def category(subject):
    match = re.match(r'^([a-z]+)(?:\([^)]*\))?!?(?::\s*|\s+)', subject, re.I)
    return CATEGORIES.get(match[1].lower(), 'Changed') if match else 'Changed'


def render():
    if git('rev-parse', '--is-shallow-repository') == 'true':
        raise ValueError('History is shallow. Run git fetch --unshallow --tags first.')
    git('rev-parse', '--verify', 'HEAD')
    tags = git('tag', '--merged', 'HEAD')
    revision = 'HEAD'
    if tags:
        tag = git('describe', '--tags', '--abbrev=0', 'HEAD')
        base = git('rev-parse', '--verify', f'refs/tags/{tag}^{{commit}}')
        revision = f'{base}..HEAD'
    groups = {name: [] for name in ('Added', 'Fixed', 'Changed', 'Removed')}
    out = git('log', '--no-merges', '-z', '--format=%h%x00%s', revision, '--')
    entries = iter(out.rstrip('\0').split('\0')) if out else iter(())
    for commit, subject in zip(entries, entries):
        name = category(subject)
        escaped = re.sub(r'([\\`*_{}\[\]<>!&])', r'\\\1', subject)
        groups[name].append(f'- {escaped} (`{commit}`)')
    lines = [START, '## [Unreleased]', '']
    for name, items in groups.items():
        if items:
            lines.extend([f'### {name}', *items, ''])
    if not any(groups.values()):
        lines.extend(['No new non-merge commits.', ''])
    return '\n'.join([*lines, END])


def save(path, block):
    existing = path.read_bytes().decode('utf-8') if path.exists() else ''
    newline = '\r\n' if '\r\n' in existing and '\n' not in existing.replace('\r\n', '') else '\n'
    block = block.replace('\n', newline)
    starts = list(re.finditer(r'^' + re.escape(START) + r'\r?$', existing, re.M))
    ends = list(re.finditer(r'^' + re.escape(END) + r'\r?$', existing, re.M))
    if starts or ends:
        if len(starts) != 1 or len(ends) != 1 or starts[0].start() >= ends[0].start():
            raise ValueError('Invalid generated section markers. The changelog was left intact.')
        end_offset = ends[0].start() + len(END)
        updated = existing[:starts[0].start()] + block + existing[end_offset:]
    else:
        if re.search(r'^##\s+\[?Unreleased\]?\b', existing, re.M | re.I):
            raise ValueError('An unmarked Unreleased section exists. Use --output with another file.')
        header = re.match(r'^#\s+[^\r\n]+(?:\r?\n|$)', existing)
        if header:
            remainder = existing[header.end():]
            updated = header[0].rstrip('\r\n') + newline * 2 + block + newline
            updated += remainder if remainder.startswith(newline) else newline + remainder
        elif existing:
            updated = block + newline * 2 + existing
        else:
            updated = '# Changelog' + newline * 2 + block + newline
    if updated == existing:
        return
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        temp = Path(handle.name)
        try:
            handle.write(updated.encode('utf-8'))
            handle.close()
            if path.exists():
                temp.chmod(stat.S_IMODE(path.stat().st_mode))
            os.replace(temp, path)
        finally:
            temp.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('-o', '--output', type=Path, default=Path('CHANGELOG.md'))
    args = parser.parse_args()
    try:
        save(args.output.resolve(), render())
    except subprocess.CalledProcessError as error:
        parser.exit(1, f"changelog: {error.stderr.decode('utf-8', 'replace').strip()}\n")
    except (OSError, ValueError) as error:
        parser.exit(1, f'changelog: {error}\n')


if __name__ == '__main__':
    main()
