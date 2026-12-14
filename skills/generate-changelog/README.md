# generate-changelog

Generates a structured `CHANGELOG.md` from your git history — commits since
the last tag, auto-categorized into **Added / Fixed / Changed / Removed**,
with breaking changes called out. Output follows the
[Keep a Changelog](https://keepachangelog.com) format.

Works as a plain bash script or as a Claude Code skill (`/generate-changelog`).

## Setup — 3 steps

1. Copy this folder into your project (or repo), e.g. `skills/generate-changelog/`.
2. Run it from the root of any git repository:

   ```bash
   bash skills/generate-changelog/changelog.sh
   ```

3. Review `CHANGELOG.md` (or preview first with `--stdout`).

That's it — no dependencies beyond `bash` and `git`.

## Claude Code skill

With Claude Code, ask for `/generate-changelog` (or "update the changelog"):
the agent loads [`SKILL.md`](SKILL.md) and runs the script for you, showing
the draft before writing anything.

## Usage

```bash
bash changelog.sh                 # commits since the last tag -> ./CHANGELOG.md
bash changelog.sh --stdout        # preview on stdout, write nothing
bash changelog.sh --from v1.2.0 --to HEAD --version 1.3.0
```

| Flag | Default | Description |
|------|---------|-------------|
| `--from <ref>` | most recent tag (full history if none) | start ref, exclusive |
| `--to <ref>` | `HEAD` | end ref |
| `--version <name>` | `Unreleased` | version label in the header |
| `-o, --output <file>` | `./CHANGELOG.md` | output path |
| `--stdout` | off | print instead of writing |
| `--include-merges` | off | include merge commits |
| `--include-chore` | off | include chore/ci/build/test/style commits under "Other" |

## How commits are categorized

- **Conventional Commits** are parsed natively:
  - `feat:` → Added, `fix:` → Fixed, `remove:`/`delete:` → Removed
  - `perf:`, `refactor:`, `revert:`, `docs:` and unknown types → Changed
  - `chore:`, `ci:`, `build:`, `test:`, `style:` → skipped (with `--include-chore`: "Other")
  - scope `feat(api): …` is kept as a **bold prefix**
  - `!` after the type or a `BREAKING CHANGE:` footer → listed under **Breaking changes**
- **Plain commits** fall back to first-word keywords: `add…` → Added,
  `fix…` → Fixed, `remove…`/`drop…`/`delete…` → Removed, everything else → Changed.
- Merge commits are excluded by default (`--no-merges`).

## Edge cases handled

- **Repo without tags** → warns and uses the full history.
- **No commits since the last tag** → exits cleanly without writing a file.
- **Multi-line commit bodies / `BREAKING CHANGE` footers** → parsed correctly.
- **Merge commits** → skipped unless `--include-merges`.

## Sample

See [`examples/CHANGELOG-requests-v2.34.0.sample.md`](../../examples/CHANGELOG-requests-v2.34.0.sample.md)
for real output generated on [psf/requests](https://github.com/psf/requests).
