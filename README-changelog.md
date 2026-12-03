# changelog.sh — structured CHANGELOG.md from git history

Generate a categorized `CHANGELOG.md` from a project's git history in one command.
Fetches commits **since the last git tag** (or all commits if untagged) and sorts
them into **Added / Changed / Fixed / Removed**.

## Usage (3 steps)

```bash
# 1. Copy the script into your repo
cp changelog.sh ./

# 2. Run it (writes ./CHANGELOG.md, or a path you pass)
bash changelog.sh

# 3. Commit the generated CHANGELOG.md
git add CHANGELOG.md && git commit -m "docs: update changelog"
```

Pass an output path to write elsewhere: `bash changelog.sh docs/CHANGELOG.md`.

## How it categorizes

1. **Conventional-commit type** (if present): `feat→Added`, `fix→Fixed`,
   `perf/refactor/style/chore→Changed`, `remove/deprecate→Removed`.
2. **Keyword fallback** for free-form messages: *add/new/implement* → Added,
   *fix/bug/resolve* → Fixed, *remove/deprecate/drop* → Removed, else Changed.

Each entry is rendered as `- <subject> ([<short-hash>])`.

## Sample output (from `ggml-org/llama.cpp`, range `b11200..b11228`)

```markdown
# Changelog

## b11228 (2026-12-03) — since b11228

### Added

- jinja : add support for dict builtin (#29477) ([33c923d])
- cuda: add F16 input to the FWHT (#29096) ([6f856c7])

### Fixed

- tests : fix ggml init (#29554) ([81ef10e])
- vulkan: fix wrong results when a mul_mat reads a slice of a larger cache (#28956) ([5262471])
- llama-bench : fix OOB access of hf_file (#29515) ([187664b])
- server : fix wake_fd warning on Windows (#29479) ([fcb3074])
```

## Requirements

`bash` + `git` (standard Unix tools, no dependencies).
