# CHANGELOG generator (Opire $50 bounty)

Delivers:

- `changelog.sh` — run from any git repo
- `SKILL.md` — Claude Code `/generate-changelog` skill
- Sample output in `samples/CHANGELOG.sample.md`

## Setup (3 steps)

1. Copy `changelog.sh` and `SKILL.md` into your target repo (or this folder as a standalone tool).
2. `chmod +x changelog.sh`
3. `./changelog.sh` → opens `CHANGELOG.md`

## Test

```bash
cd /path/to/any/git/repo
/path/to/changelog.sh
```

## PR checklist (issue #1)

- [ ] Comment `/opire try` on https://github.com/claude-builders-bounty/claude-builders-bounty/issues/1
- [ ] PR includes this README, script, skill, and **sample output** from a real repo
- [ ] Opire account connected for payout on merge (bind wallet on opire.dev — not in this repo)