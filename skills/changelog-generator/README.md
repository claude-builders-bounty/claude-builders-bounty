# changelog-generator

A dependency-free bash script that turns git history into a structured
`CHANGELOG.md` using [Conventional Commits](https://www.conventionalcommits.org/).

Fetches commits **since the last tag**, auto-categorizes them into
**Added / Fixed / Changed / Removed**, and writes a Keep-a-Changelog-style section.

Solves bounty [#1](https://github.com/claude-builders-bounty/claude-builders-bounty/issues/1).

## Install (3 steps)

```bash
# 1. copy the script into your repo root
cp changelog.sh /path/to/your/repo/changelog.sh
# 2. make it executable
chmod +x /path/to/your/repo/changelog.sh
# 3. run it from the repo root
bash changelog.sh
```

That's it — no npm install, no Python, no API keys. Requires only `bash` + `git`.

## Usage

```bash
bash changelog.sh                          # commits since the last git tag
bash changelog.sh --from v1.2.0            # commits since a specific tag
bash changelog.sh --version 1.3.0          # custom section heading
bash changelog.sh --output docs/CHANGES.md # custom output file
bash changelog.sh --help
```

Or, inside Claude Code, use the bundled slash command:

```
/generate-changelog
```

## Categorization

| Commit prefix | Section |
|---|---|
| `feat:`, `feature:`, `add:`, `new:` | **Added** |
| `fix:`, `bugfix:`, `hotfix:`, `bug:` | **Fixed** |
| `remove:`, `delete:`, `drop:`, `deprecate:` | **Removed** |
| anything else (`refactor:`, `perf:`, `docs:`, `chore:`, …) | **Changed** |

Scopes are preserved, e.g. `feat(auth): add SSO` becomes `- auth: add SSO`.
A `!` (e.g. `feat(api)!: drop v1`) is rendered as `**BREAKING**`.

## Tested on a real repo

Run against [`pmndrs/zustand`](https://github.com/pmndrs/zustand):

- from `v5.0.0` → **296 commits**, correctly split across Added / Fixed / Changed;
- from `v5.0.16` → the 7-commit output in [`sample-output.md`](./sample-output.md).

No commits since the last tag produces a clean empty section instead of an error.

## Files

- `changelog.sh` — the generator.
- `sample-output.md` — real output from `pmndrs/zustand`.
- `commands/generate-changelog.md` — optional Claude Code slash command.
