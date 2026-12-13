# generate-changelog

Structured `CHANGELOG.md` from git history. One bash script, plus a Claude Code skill wrapper.

## Setup (3 steps)

```bash
curl -O https://raw.githubusercontent.com/<you>/generate-changelog/main/changelog.sh   # 1. fetch
chmod +x changelog.sh                                                                  # 2. make it runnable
./changelog.sh                                                                         # 3. print the section for commits since the last tag
```

Want it written to disk: `./changelog.sh --write` prepends the section to `CHANGELOG.md`.

## Usage

```bash
./changelog.sh                        # since the last tag, stdout
./changelog.sh --write                # prepend to CHANGELOG.md
./changelog.sh --since v1.2.0         # explicit base
./changelog.sh --version 1.3.0        # heading text (default: Unreleased)
```

As a Claude Code skill: drop `SKILL.md` into `~/.claude/skills/generate-changelog/` and run `/generate-changelog`.

## Categorisation

| Prefix or keyword | Section |
|---|---|
| `feat`, `add`, `new` | Added |
| `fix`, `hotfix`, `bug` | Fixed |
| `remove`, `drop`, `delete` | Removed |
| `refactor`, `perf`, `docs`, `chore`, `ci`, `style`, `test`, anything else | Changed |

A `!` after the type (`feat(api)!:`) or `BREAKING CHANGE` anywhere in the body
moves the entry into its own **⚠️ Breaking changes** section instead of its
category. Rationale: a reader who misses an "Added" line is fine; a reader who
misses a break is not. The break gets its own heading and the commit does not
also appear under Added — duplicated entries are how people learn to skim.

## Samples in this PR

- `SAMPLE-synthetic.md` — a throwaway repo built for this bounty, one commit per
  category plus a breaking change, so every section is non-empty
- `SAMPLE-real.md` — run against a real branch
  (`Yan-dsh/openbuild-gallery`, commits since `main`)

## Limits

Classification is by convention, not by understanding. A repo that writes
`"Update stuff"` for a feature lands in Changed; the script does not guess and
does not relabel history. Empty sections are printed only when they have content,
so a small release does not ship six empty headings.
