#!/usr/bin/env python3
import subprocess, sys, re, datetime
def git_log():
    out = subprocess.check_output(['git','log','--pretty=format:%ad|%s','--date=short'], text=True)
    return out.splitlines()
def classify(subject):
    m = re.match(r'^(\w+)(\([^)]+\))?(!)?:\s*(.+)$', subject)
    if not m: return 'Changed', subject.strip()
    t, _, bang, msg = m.groups()
    if bang or 'BREAKING CHANGE' in subject: return 'Breaking', msg.strip()
    return {'feat':'Added','fix':'Fixed','perf':'Changed','refactor':'Changed','docs':'Documentation','chore':'Chores'}.get(t,'Changed'), msg.strip()
def main():
    version = sys.argv[1] if len(sys.argv) > 1 else 'Unreleased'
    date = datetime.date.today().isoformat()
    groups = {}
    for line in git_log():
        if '|' not in line: continue
        _, subject = line.split('|', 1)
        if subject.startswith('Merge ') or subject.startswith('chore: release'): continue
        section, msg = classify(subject)
        groups.setdefault(section, []).append(msg)
    order = ['Breaking','Added','Fixed','Changed','Documentation','Chores']
    print(f'## [{version}] - {date}\n')
    for sec in order:
        if groups.get(sec):
            print(f'### {sec}')
            for msg in dict.fromkeys(groups[sec]):
                print(f'- {msg}')
            print()
if __name__ == '__main__': main()