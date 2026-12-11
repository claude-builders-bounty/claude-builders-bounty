# Test results

All tests were run on 2026-12-11 with `bash 5.2.21` and git. No test
submitted anything to GitHub; everything below ran locally.

## Test 1 — Real public repo with tags (auto range)

Repo: [`sindresorhus/is`](https://github.com/sindresorhus/is) (cloned from
GitHub), latest tag `v8.1.0`.

```bash
git clone https://github.com/sindresorhus/is.git
cd is
bash changelog.sh
```

Result: **PASS**

```text
Wrote 2 commit(s) since v8.1.0 to CHANGELOG.md
  Added: 0, Fixed: 1, Changed: 1, Removed: 0
```

- `git log v8.1.0..HEAD --no-merges --oneline | wc -l` = 2, matching the
  2 bullet entries in the output.
- "Fix CI" → Fixed (keyword fallback), "Meta tweaks" → Changed (unmatched
  bucket) — no commit dropped.

## Test 2 — Real public repo with tags (explicit wide range)

Same repo, explicit range covering more history:

```bash
bash changelog.sh --range v7.2.0..HEAD
```

Result: **PASS** — 13 commits, Added 3, Fixed 6, Changed 4, Removed 0.
Bullet count (13) equals
`git log v7.2.0..HEAD --no-merges --oneline | wc -l` (13). This output is
saved as [`examples/SAMPLE-CHANGELOG.md`](examples/SAMPLE-CHANGELOG.md).
Non-conventional subjects in this repo (e.g. "Add `negativeInteger`…",
"Fix `isInRange`…", "Require Node.js 22") were categorised by the keyword
fallback / unmatched bucket, with none dropped.

## Test 3 — Repo with no tags (fallback to first commit)

A local repo created for the test, with 8 commits and **no tags**:

```bash
git init repo && cd repo
# commits: "feat: add user login", "fix: correct off-by-one in parser",
# "refactor: simplify validation logic", "Remove deprecated legacy endpoint",
# "Add dark mode toggle", "Fix crash when file is empty",
# "Update README with new screenshots", plus a side-branch "feat: add
# export button" merged with --no-ff
bash changelog.sh
```

Result: **PASS**

```text
Wrote 8 commit(s) since first commit 067a4d7 to CHANGELOG.md
  Added: 3, Fixed: 2, Changed: 2, Removed: 1
```

- The no-tag fallback worked: `git describe` failed, the script used
  `git rev-list --max-parents=0 HEAD` and covered the whole history.
- All four categories were exercised, including Removed
  ("Remove deprecated legacy endpoint" → Removed).
- The merge commit ("Merge branch 'side'") was excluded by `--no-merges`:
  9 commits total in the repo, 8 bullets in the output.

## Test 4 — Idempotency (run twice, diff)

Run on every output above:

```bash
cp CHANGELOG.md run1.md
bash changelog.sh   # same arguments as the first run
diff run1.md CHANGELOG.md
```

Result: **PASS** on all three outputs — `diff` reported no differences.
Re-running updates the section between the
`<!-- changelog:start -->` / `<!-- changelog:end -->` markers instead of
duplicating it.

## Test 5 — Entry-count audit (SKILL.md verification step 2)

For each test, bullet entries in the generated file were counted with
`grep -c '^- '` and compared with
`git log <range> --no-merges --oneline | wc -l`.

Result: **PASS** in all cases (2 = 2, 13 = 13, 8 = 8).

## Bug found and fixed during testing

The first version of the script dropped the last commit of the range: `git
log` emits its final line without a trailing newline, and a plain
`while read` loop exits before processing it (the real-repo test counted
1 commit instead of 2). Fixed by looping with
`while IFS='|' read -r subject hash || [ -n "$subject" ]`, then re-ran all
tests above with the fixed script.
