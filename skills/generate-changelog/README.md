# Generate Structured CHANGELOG (`SKILL.md` + `changelog.sh`)

Automatically generates a Keep-a-Changelog formatted `CHANGELOG.md` from git commits since the latest tag, categorizing entries into **Added**, **Fixed**, **Changed**, and **Removed**.

## Setup & Usage (3 Steps)

1. Copy the skill and script into your Claude Code skills directory:
   ```bash
   mkdir -p ~/.claude/skills/generate-changelog && cp skills/generate-changelog/SKILL.md skills/generate-changelog/changelog.sh ~/.claude/skills/generate-changelog/
   ```

2. Run directly via Bash (or invoke `/generate-changelog` inside Claude Code):
   ```bash
   bash ~/.claude/skills/generate-changelog/changelog.sh CHANGELOG.md
   ```

3. Run the verification test suite:
   ```bash
   python3 -m unittest discover -v -s skills/generate-changelog/tests
   ```

## Sample Output (Generated on `claude-builders-bounty/claude-builders-bounty`)

```markdown
# Changelog

All notable changes to this project will be documented in this file.

## [v0.1.0] - 2026-12-07 (initial history)

### Added
- Add /generate-changelog skill and changelog.sh generator (Fixes #1) (`dddc047` — Abdiwahab-codes)
- Initial README with bounty board (`1aeae2a` — claudebounty)
```
