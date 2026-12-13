# Git changelog generator

1. Install Git and Python 3.10+; copy this folder locally.
2. In a Git repository, run `bash /path/to/changelog.sh` (or `python /path/to/changelog.py`).
3. Review `CHANGELOG.md`. Existing output is protected; use `--force` only to explicitly replace it.

Options: `--repo PATH --output PATH --release VERSION`. No network calls, package installs or AI service required. Uses the latest reachable tag selected by `git describe`; absent tags, reads all local history. Fetch missing history/tags yourself for a shallow clone. Conventional commits map feat/add to Added, fix/bugfix/revert to Fixed, removal subjects to Removed, and remaining changes to Changed. Breaking changes are highlighted. Unconventional subjects are retained, not guessed away.

Run tests: `python -m unittest -v` in this folder. `sample-agent402.md` records a run against a public repository, at [Agent402 ba7670e](https://github.com/agent402-dev/agent402-toolkit/commit/ba7670e9e137dc804dc2af391505fb15777962b0) with full history and tags. Ten commits follow release-2026-12-09a.

Developed with assistance from Codex.
