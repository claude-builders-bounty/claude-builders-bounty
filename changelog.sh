#!/usr/bin/env bash
set -euo pipefail
python3 - <<'PY'
import os, pathlib, re, subprocess, tempfile

def git(*args):
    return subprocess.check_output(['git', *args], encoding='utf-8', errors='replace')

git('rev-parse','--verify','HEAD')
tag = git('describe','--tags','--abbrev=0','--always','HEAD').strip()
has_tag = bool(git('tag','--list',tag).strip())
if not has_tag and git('rev-parse','--is-shallow-repository').strip()=='true':
    raise SystemExit('Fetch full history and tags first.')
rev = 'refs/tags/'+tag+'..HEAD' if has_tag else 'HEAD'
groups = {k:[] for k in ('Added','Fixed','Changed','Removed')}
for line in git('log','--no-merges','--format=%h %s',rev).splitlines():
    sha,_,subject = line.partition(' ')
    word = re.match(r'\w+',subject.lower().strip())
    key = word[0] if word else ''
    group = ('Added' if key in ('feat','feature','add','added','introduce','implement') else
             'Fixed' if key in ('fix','fixed','fixes','bugfix','hotfix','correct','resolve') else
             'Removed' if key in ('remove','removed','drop','delete','deletefile') else 'Changed')
    safe = subject.replace('&','&amp;').replace('<','&lt;').replace('>','&gt;').replace('[',r'\[')
    groups[group].append(f'- {safe or "Untitled"} (`{sha}`)')
start,end='<!-- git-history:start -->','<!-- git-history:end -->'
lines=[start,'## [Unreleased]','']
for title,items in groups.items():
    if items: lines.extend(['### '+title,'',*items,''])
if not any(groups.values()): lines.extend(['No changes yet.',''])
block='\n'.join(lines+[end])
path=pathlib.Path('CHANGELOG.md')
if path.is_symlink(): raise SystemExit('Refusing symlink')
old=path.read_text(encoding='utf-8') if path.exists() else '# Changelog\n'
if start in old or end in old:
    if old.count(start)!=1 or old.count(end)!=1 or old.index(start)>old.index(end):
        raise SystemExit('Check generated markers')
    new=old[:old.index(start)]+block+old[old.index(end)+len(end):]
else:
    if re.search(r'^##\s+\[?Unreleased\]?',old,re.M|re.I):
        raise SystemExit('Resolve existing Unreleased section before generating')
    heading,_,rest=old.partition('\n')
    if not heading.startswith('# '): heading,rest='# Changelog',old
    new=heading+'\n\n'+block+'\n\n'+rest
with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir='.',delete=False) as f:
    f.write(new)
os.replace(f.name,path)
PY
