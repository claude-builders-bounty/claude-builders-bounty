#!/usr/bin/env bash
set -euo pipefail
python3 - "$@" <<'PY'
import json,sys,os,re,subprocess,tempfile
from pathlib import Path
def git(*args):
    return subprocess.check_output(['git',*args],text=True,errors='replace').strip()
if len(sys.argv)==3 and sys.argv[1]=='--preview':
    # Newest first, already filtered to the desired range. Never write in preview mode.
    records=json.loads(Path(sys.argv[2]).read_text(encoding='utf8'))
    rows=[]
    for item in records:
        if not re.fullmatch('[a-f0-9]{40}',item['sha']):
            raise SystemExit('Expected full GitHub commit hashes')
        rows.append(item['sha'][:7]+'\t'+item['message'].partition('\n')[0])
    target=None
elif len(sys.argv)==1:
    root=Path(git('rev-parse','--show-toplevel'))
    target=root/'CHANGELOG.md'
    if target.is_symlink(): raise SystemExit("Refusing to replace a symlink")
    head=git('rev-parse','--verify','HEAD')
    if git('rev-parse','--is-shallow-repository')=='true':
        raise SystemExit('Fetch full history and tags first')
    base=git('describe','--tags','--abbrev=0','--always',head)
    span=base+'..'+head if base in git('tag','--list').splitlines() else head
    rows=git('log','--no-merges','--format=%h%x09%s',span,'--').splitlines()
else:
    raise SystemExit('Usage: bash changelog.sh [--preview history.json]')
groups={k:[] for k in ('Added','Fixed','Changed','Removed')}
for row in rows:
    sha,_,subject=row.partition('\t')
    m=re.match(r'^(\w+)(?:\([^)]*\))?!?:\s*(.+)',subject)
    kind,desc=m.groups() if m else ('',subject)
    key='Changed'
    if kind.lower() in ('remove','delete','drop') or re.match(r'^(remove[ds]?|delete[ds]?|drop|dropped)\b',desc,re.I): key='Removed'
    elif kind.lower() in ('fix','bugfix','hotfix') or re.match(r'^(fix|fixes|fixed|resolve|resolved)\b',desc,re.I): key='Fixed'
    elif kind.lower() in ('feat','add','feature') or re.match(r'^(add|adds|added|introduce)\b',desc,re.I): key='Added'
    safe=re.sub(r'([\\*_\[\]<>\x60])',r'\\\1',desc or '(empty subject)')
    groups[key].append(f'- {safe} (`{sha}`)')
start='<!-- git-notes:start -->'
end='<!-- git-notes:end -->'
old=target.read_text() if target and target.exists() else '# Changelog\n'
if old.count(start)!=old.count(end) or old.count(start)>1 or old.find(start)>old.find(end):
    raise SystemExit('Check existing git-notes markers')
if start in old:
    before,after=old.split(start);after=after.split(end,1)[1]
else:
    title,_,body=old.partition('\n')
    before,after=(title+'\n\n','\n\n'+body) if title.startswith('# ') else ('# Changelog\n\n','\n\n'+old)
lines=[start,'## Unreleased']
for title,items in groups.items():
    if items: lines.extend(['','### '+title,'',*items])
if len(lines)==2: lines.extend(['','No unreleased changes.'])
lines.append(end)
output=(before+'\n'.join(lines)+after).rstrip()+'\n'
if target is None:
    print(output,end='')
    sys.exit(0)
if output!=old:
    with tempfile.NamedTemporaryFile('w',dir=root,delete=False,encoding='utf8') as f:
        f.write(output)
    os.chmod(f.name,(target.stat().st_mode & 0o777) if target.exists() else 0o644)
    os.replace(f.name,target)
print(target)
PY
