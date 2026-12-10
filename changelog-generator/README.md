# changelog-generator

Turn a repository's git history into a structured, Keep a Changelog–formatted `CHANGELOG.md` — commits since the last release tag, auto-categorized into **Added / Changed / Removed / Fixed**. Pure Python 3 standard library: zero dependencies, works on Windows/macOS/Linux.

## Setup (3 steps)

1. Copy this folder somewhere on your machine.
2. Make sure Python 3 is installed (check with `python3 --version`).
3. Run it against any git repository:

   ```bash
   python3 generate_changelog.py --repo /path/to/your/repo -o CHANGELOG.md
   ```

## Other ways to run it

- **As a Claude Code skill** (the `/generate-changelog` command): copy this folder into your project's `.claude/skills/generate-changelog/` and ask Claude Code to generate a changelog.
- **Bash wrapper** (same options, for shell users): `bash changelog.sh --repo /path/to/your/repo`

## Options

| Flag | Effect |
|------|--------|
| `--repo PATH` | Repository to scan (default: current directory) |
| `--since REF` | Include commits after this ref (default: last reachable tag) |
| `--all` | Use the full history — for repos without any tags yet |
| `-o, --output PATH` | Write to a file (default: print to stdout) |

Run it right before tagging a release for a release-named section (`## [v1.2.0] - …`), or before tagging to get `## [Unreleased]`.

## How categorization works

Commit subjects are matched against English keyword heuristics — `fix`, `bug`, `crash`, … → **Fixed**; `add`, `new`, `implement`, `support`, … → **Added**; `remove`, `delete`, `deprecate`, … → **Removed**; everything else → **Changed**. Conventional-commit prefixes (`feat:`, `fix:`, `chore:`, …) are stripped from the output. The rules are transparent regexes at the top of `generate_changelog.py` — tweak them if your project's commit style needs it.
