---
name: generate-changelog
description: Generate a structured CHANGELOG.md from a repository's git history, categorized since the last release tag. Use when the user asks to create or update a changelog, draft release notes, or summarize commits since the last version. Corresponds to the /generate-changelog command.
---

# /generate-changelog

Generate a Keep a Changelog–formatted `CHANGELOG.md` from this repository's git history.

## Steps

1. Confirm the current working directory is inside a git repository (ask the user otherwise).
2. Run the bundled generator, scoped to the repository:

   ```bash
   python3 <path-to>/generate_changelog.py --repo .
   ```

   - If the repository has no tags yet, add `--all` to generate from the full history.
   - To scope to an explicit range, pass `--since <tag-or-ref>`.
3. If the user wants the file written, add `-o CHANGELOG.md`; otherwise show the generated markdown in the chat.
4. Commit messages that use a conventional-commit prefix (`feat:`, `fix:`, …) have the prefix stripped automatically and are categorized into Added / Changed / Removed / Fixed by keyword heuristics. If a commit looks mis-categorized, mention it and offer to adjust the output by hand — never silently edit categories.

## Notes

- The script is pure Python standard library: no installation steps are required.
- `bash changelog.sh` (same folder) is an equivalent entry point for non-Claude-Code use.
