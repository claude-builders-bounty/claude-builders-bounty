# Changelog Generator

Generate a structured `CHANGELOG.md` from your git history, auto-categorized
into **Added / Changed / Fixed / Removed**. Works as a bash script or a Claude
Code skill.

## Setup (3 steps)

1. Copy `changelog.sh` into your repository (or add this folder as a skill).
2. Make it executable: `chmod +x changelog.sh`.
3. Run it: `bash changelog.sh`.

That's it — no dependencies beyond `git`.

## Usage

```bash
bash changelog.sh                 # write CHANGELOG.md from the last tag
bash changelog.sh --since v1.2.0  # start from a specific tag
bash changelog.sh -o RELEASES.md  # choose the output file
bash changelog.sh --stdout        # preview without writing
```

## What it does

- Reads commits **since the most recent git tag** (or full history if none).
- Categorizes each commit by its message prefix (Conventional Commits style):
  - `feat:` / `add:` → **Added**
  - `fix:` / `bugfix:` → **Fixed**
  - `refactor:` / `perf:` / `docs:` / `chore:` → **Changed**
  - `remove:` / `delete:` → **Removed**
  - A `!` after the type, or "breaking" → Changed + `[BREAKING]`
- Writes a [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)-formatted
  `CHANGELOG.md`, keeping each commit's short hash for traceability.

## As a Claude Code skill

Copy `SKILL.md` into `.claude/skills/generate-changelog/SKILL.md` (or your
skills directory) and invoke `/generate-changelog`.

## Sample output

See `sample-output/CHANGELOG.md` for a generated example from a real repo.
