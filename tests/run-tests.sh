#!/usr/bin/env bash
#
# tests/run-tests.sh - regression suite for changelog.sh
#
# Zero framework: builds throwaway git repos in a temp directory, runs
# changelog.sh against them and checks output + exit codes.
#
# Usage: bash tests/run-tests.sh
#
set -u

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
CHANGELOG_SH="${SCRIPT_DIR}/../skills/generate-changelog/changelog.sh"

REQUESTS_REPO="${REQUESTS_REPO:-}"
if [ -n "$REQUESTS_REPO" ]; then
  REQUESTS_REPO="$(cd "$REQUESTS_REPO" && pwd)" || exit 1
fi

REAL_CHANGELOGS="${REAL_CHANGELOGS:-}"
if [ -n "$REAL_CHANGELOGS" ]; then
  REAL_CHANGELOGS="$(cd "$REAL_CHANGELOGS" && pwd)" || exit 1
fi

PASS=0
FAIL=0
TMPROOT=""

cleanup() {
  if [ -n "$TMPROOT" ] && [ -d "$TMPROOT" ]; then
    rm -rf "$TMPROOT"
  fi
}
trap cleanup EXIT

TMPROOT="$(mktemp -d)" || exit 1

ok()   { PASS=$((PASS + 1)); printf 'ok   %s\n' "$1"; }
bad()  { FAIL=$((FAIL + 1)); printf 'FAIL %s\n' "$1"; }

check() { # check <name> <condition-result>
  if [ "$2" -eq 0 ]; then ok "$1"; else bad "$1"; fi
}

contains() { # contains <haystack> <needle>  -> exit 0/1
  case "$1" in
    *"$2"*) return 0 ;;
    *)      return 1 ;;
  esac
}

new_repo() { # new_repo <name>
  local dir="${TMPROOT}/$1"
  mkdir -p "$dir"
  (
    cd "$dir"
    git init -q -b main .
    git config core.autocrlf false
    git config commit.gpgsign false
    git config core.hooksPath /dev/null
    git config user.name "Test User"
    git config user.email "test@example.com"
  )
  echo "$dir"
}

commit() { # commit <repo-dir> <subject> [body-paragraph]
  local dir="$1" subject="$2"; shift 2
  echo "change-$RANDOM-$$" >> "${dir}/file.txt"
  (
    cd "$dir"
    git add -A
    if [ $# -gt 0 ]; then
      git commit -q -m "$subject" -m "$*"
    else
      git commit -q -m "$subject"
    fi
  )
}

run_cl() { # run_cl <repo-dir> [args...] ; sets OUT, RC
  local dir="$1"; shift
  OUT="$( cd "$dir" && bash "$CHANGELOG_SH" "$@" 2>&1 )"
  RC=$?
}

# --------------------------------------------------------------------------
# 1. Basic categorization (conventional + plain keywords + scope)
# --------------------------------------------------------------------------
R="$(new_repo basic)"
commit "$R" "feat: add user authentication"
commit "$R" "feat(api): add /v2 endpoints"
commit "$R" "fix: correct parsing of ISO dates"
commit "$R" "refactor: simplify the cache layer"
commit "$R" "remove unused helper scripts"
commit "$R" "chore: bump dependencies"
run_cl "$R" --stdout
first_hash="$(git -C "$R" rev-parse --short HEAD~5)"
check "basic: feat -> Added"            "$(contains "$OUT" '### Added' && contains "$OUT" 'add user authentication'; echo $?)"
check "basic: hash rendered on one line" "$(contains "$OUT" "(\`${first_hash}\`)"; echo $?)"
check "basic: no split hash lines"       "$([ "$(printf '%s\n' "$OUT" | grep -c '(`$')" -eq 0 ]; echo $?)"
check "basic: scope kept bold"          "$(contains "$OUT" '**api:** add /v2 endpoints'; echo $?)"
check "basic: fix -> Fixed"             "$(contains "$OUT" '### Fixed' && contains "$OUT" 'correct parsing of ISO dates'; echo $?)"
check "basic: refactor -> Changed"      "$(contains "$OUT" '### Changed' && contains "$OUT" 'simplify the cache layer'; echo $?)"
check "basic: remove keyword -> Removed" "$(contains "$OUT" '### Removed' && contains "$OUT" 'remove unused helper scripts'; echo $?)"
check "basic: chore skipped by default" "$([ "$(contains "$OUT" 'bump dependencies'; echo $?)" -ne 0 ]; echo $?)"

# --------------------------------------------------------------------------
# 2. M4: keyword fallback improvements + "prefix:" lead-ins
# --------------------------------------------------------------------------
R="$(new_repo keywords)"
commit "$R" "sessions: fix hooks type"
commit "$R" "Prevent Response self-reference in redirect history"
commit "$R" "Preserve leading slashes in request path_url"
commit "$R" "Port bpo-39057 to Requests"
commit "$R" "Update the contributing guide"
run_cl "$R" --stdout
check "M4: 'sessions: fix ...' -> Fixed"  "$(contains "$OUT" '### Fixed' && contains "$OUT" 'sessions: fix hooks type'; echo $?)"
check "M4: Prevent -> Fixed"              "$(contains "$OUT" 'Prevent Response self-reference'; echo $?)"
check "M4: fixed section has 4 entries"   "$([ "$(printf '%s\n' "$OUT" | sed -n '/### Fixed/,/###/p' | grep -c '^- ')" -eq 4 ]; echo $?)"
check "M4: Port -> Fixed"                 "$(contains "$OUT" 'Port bpo-39057'; echo $?)"
check "M4: Update stays Changed"          "$(contains "$OUT" 'Update the contributing guide'; echo $?)"

# --------------------------------------------------------------------------
# 3. M3: breaking changes
# --------------------------------------------------------------------------
R="$(new_repo breaking)"
commit "$R" "chore!: drop Node 16 support"
run_cl "$R" --stdout
check "M3a: breaking counted with only breaking commit (rc=0)" "$([ "$RC" -eq 0 ]; echo $?)"
check "M3a: Breaking changes section present"                 "$(contains "$OUT" '### Breaking changes' && contains "$OUT" 'drop Node 16 support'; echo $?)"

R="$(new_repo breaking2)"
commit "$R" "feat: add thing with tricky body" "This is not a breaking change."
run_cl "$R" --stdout
check "M3b: 'not a breaking change' body is NOT breaking" "$([ "$(contains "$OUT" '### Breaking changes'; echo $?)" -ne 0 ]; echo $?)"

R="$(new_repo breaking3)"
cd "$R"

{ echo 'feat(core): change default config format'; echo; echo 'BREAKING CHANGE: the config file is now TOML instead of YAML'; for i in $(seq 1 5000); do echo "continuation line $i with some padding text to grow the body"; done; } > big.txt
git add -A && git commit -q -F big.txt
rm big.txt
run_cl "$R" --stdout
check "M3c: huge body + valid footer -> Breaking present" "$(contains "$OUT" '### Breaking changes' && contains "$OUT" 'change default config format'; echo $?)"

R="$(new_repo breaking4)"
commit "$R" "feat: something" "BREAKING-CHANGE: renamed the public API"
run_cl "$R" --stdout
check "M3: BREAKING-CHANGE: token detected" "$(contains "$OUT" '### Breaking changes'; echo $?)"

# --------------------------------------------------------------------------
# 4. C1: existing changelog preserved / replaced / --force
# --------------------------------------------------------------------------
R="$(new_repo preserve)"
commit "$R" "feat: first feature"
git -C "$R" tag v0.1.0
commit "$R" "feat: second feature"
run_cl "$R" --version 0.2.0
check "C1: writes CHANGELOG.md" "$([ -f "$R/CHANGELOG.md" ]; echo $?)"
run_cl "$R" --version 0.3.0
check "C1: previous release preserved" "$(contains "$(cat "$R/CHANGELOG.md")" '## 0.2.0' && contains "$(cat "$R/CHANGELOG.md")" 'second feature'; echo $?)"
check "C1: new version section added"  "$(contains "$(cat "$R/CHANGELOG.md")" '## 0.3.0' && contains "$(cat "$R/CHANGELOG.md")" 'second feature'; echo $?)"
run_cl "$R" --version 0.3.0
n_sections="$(grep -c '^## 0.3.0' "$R/CHANGELOG.md")"
check "C1: same version replaced, not duplicated" "$([ "$n_sections" -eq 1 ]; echo $?)"

R="$(new_repo refuse)"
commit "$R" "feat: something"
echo "IMPORTANT CUSTOM CONTENT" > "$R/CHANGELOG.md"
run_cl "$R"
check "C1: refuses non-changelog file (rc=1)" "$([ "$RC" -eq 1 ]; echo $?)"
check "C1: refuses with clear message"        "$(contains "$OUT" 'refusing to overwrite'; echo $?)"
check "C1: file untouched"                    "$(contains "$(cat "$R/CHANGELOG.md")" 'IMPORTANT CUSTOM CONTENT'; echo $?)"
run_cl "$R" --force
check "C1: --force overwrites (rc=0)" "$([ "$RC" -eq 0 ]; echo $?)"
check "C1: --force replaced content"  "$([ "$(contains "$(cat "$R/CHANGELOG.md")" 'IMPORTANT CUSTOM CONTENT'; echo $?)" -ne 0 ]; echo $?)"

# --------------------------------------------------------------------------
# 5. M2: --to with intermediate refs and tags
# --------------------------------------------------------------------------
R="$(new_repo toref)"
for i in 1 2 3 4 5 6 7 8 9 10 11; do commit "$R" "feat: feature $i"; done
git -C "$R" tag v11
commit "$R" "fix: regression"
commit "$R" "Release v12"
git -C "$R" tag v12
run_cl "$R" --to 'v12^' --stdout
check "M2: --to v12^ includes the regression fix" "$(contains "$OUT" 'regression'; echo $?)"
check "M2: --to v12^ excludes the release commit" "$([ "$(contains "$OUT" 'Release v12'; echo $?)" -ne 0 ]; echo $?)"
check "M2: --to v12^ rc=0" "$([ "$RC" -eq 0 ]; echo $?)"
run_cl "$R" --to v12 --stdout
check "M2: --to v12 (tag) ends at the tag" "$(contains "$OUT" 'regression' && contains "$OUT" 'Release v12'; echo $?)"
run_cl "$R" --stdout
check "M2: default from HEAD uses last tag v12" "$(contains "$OUT" 'no commits in range'; echo $?)"

# --------------------------------------------------------------------------
# 6. Repo without tags -> full history + warning, rc=0
# --------------------------------------------------------------------------
R="$(new_repo notags)"
commit "$R" "feat: untaged feature"
run_cl "$R" --stdout
check "notags: rc=0"        "$([ "$RC" -eq 0 ]; echo $?)"
check "notags: warning"     "$(contains "$OUT" 'no git tags found'; echo $?)"
check "notags: full history" "$(contains "$OUT" 'untaged feature'; echo $?)"

# --------------------------------------------------------------------------
# 7. Empty range -> clean exit, no file written
# --------------------------------------------------------------------------
R="$(new_repo empty)"
commit "$R" "feat: only commit"
git -C "$R" tag v1.0.0
run_cl "$R"
check "empty: rc=0" "$([ "$RC" -eq 0 ]; echo $?)"
check "empty: message" "$(contains "$OUT" 'no commits in range'; echo $?)"
check "empty: no file written" "$([ ! -f "$R/CHANGELOG.md" ]; echo $?)"

# --------------------------------------------------------------------------
# 8. Merge commits: excluded by default, included under Changed
# --------------------------------------------------------------------------
R="$(new_repo merges)"
commit "$R" "feat: main line"
git -C "$R" checkout -q -b side
commit "$R" "feat: side work"
git -C "$R" checkout -q main
git -C "$R" merge -q --no-ff side -m "Merge branch 'side'"
run_cl "$R" --stdout
check "merges: excluded by default" "$([ "$(contains "$OUT" 'Merge branch'; echo $?)" -ne 0 ]; echo $?)"
check "merges: side work still listed" "$(contains "$OUT" 'side work'; echo $?)"
run_cl "$R" --include-merges --stdout
check "merges: included under Changed" "$(contains "$OUT" '### Changed' && contains "$OUT" 'Merge branch'; echo $?)"

# --------------------------------------------------------------------------
# 9. m3: NUL-delimited parsing - control chars in body/subject are safe
# --------------------------------------------------------------------------
R="$(new_repo controlchars)"
printf 'x' > "$R/file.txt"
git -C "$R" add -A
git -C "$R" commit -q -m "$(printf 'feat: subject with \x1f and \x1e inside')"
run_cl "$R" --stdout
check "m3: subject with control chars intact" "$(contains "$OUT" 'subject with'; echo $?)"
check "m3: no phantom commits" "$([ "$(printf '%s\n' "$OUT" | grep -c '^- ')" -eq 1 ]; echo $?)"

# --------------------------------------------------------------------------
# 10. m4: HTML in subject neutralized
# --------------------------------------------------------------------------
R="$(new_repo html)"
commit "$R" 'fix: hide <input> and <!-- note'
run_cl "$R" --stdout
check "m4: < escaped"     "$(contains "$OUT" '\<input\>'; echo $?)"
check "m4: comment neutralized" "$(contains "$OUT" '\<!-- note'; echo $?)"

# --------------------------------------------------------------------------
# 11. --help and unknown option
# --------------------------------------------------------------------------
run_cl "$TMPROOT" --help 2>/dev/null || true
OUT="$(bash "$CHANGELOG_SH" --help 2>&1)"; RC=$?
check "help: rc=0" "$([ "$RC" -eq 0 ]; echo $?)"
check "help: no leaked code" "$([ "$(contains "$OUT" 'set -euo pipefail'; echo $?)" -ne 0 ]; echo $?)"
check "help: documents --force" "$(contains "$OUT" '--force'; echo $?)"
bash "$CHANGELOG_SH" --bogus >/dev/null 2>&1; RC=$?
check "unknown option: rc=1" "$([ "$RC" -eq 1 ]; echo $?)"

# --------------------------------------------------------------------------
# 12. Whole-file round trips, bracketed labels, references and CRLF
# --------------------------------------------------------------------------
R="$(new_repo roundtrip)"
commit "$R" 'feat: fresh entry'
file="$R/CHANGELOG.md"
printf '# Changelog\n\nIntro text\n\n## 1.0\n\nOld\n' > "$file"
run_cl "$R"
check "insert after preamble" "$(grep -q '^Intro text$' "$file" && grep -q '^## Unreleased ' "$file" && grep -q '^Old$' "$file"; echo $?)"
cp "$file" "$R/first"
run_cl "$R"
check "second generation identical byte for byte" "$([ "$RC" -eq 0 ] && cmp -s "$file" "$R/first"; echo $?)"

printf '# Changelog\r\n\r\n## [Unreleased]\r\n\r\nDraft\r\n\r\n## [1.2] - 2020-01-01\r\n\r\nOld\r\n\r\n' > "$file"
printf '[Unreleased]: https://example.org/next\r\n[1.2]: https://example.org/old\r\n' > "$R/links"
cat "$R/links" >> "$file"
run_cl "$R"
check "replace [Unreleased] in place" "$(grep -q '^## \[Unreleased\] - ' "$file" && ! grep -q 'Draft' "$file" && grep -q 'Old' "$file"; echo $?)"
run_cl "$R" --version 1.2
check "replace last [1.2] without duplicating" "$([ "$(grep -c '^## ' "$file")" -eq 2 ] && grep -q '^## \[1.2\] - ' "$file" && ! grep -q 'Old' "$file"; echo $?)"
check "keep final link definitions" "$(tail -n 2 "$file" | cmp -s - "$R/links"; echo $?)"
check "CRLF throughout" "$(awk -v BINMODE=3 '!/\r$/ {exit 1}' "$file"; echo $?)"
cp "$file" "$R/first"
run_cl "$R" --version 1.2
check "bracketed CRLF round trip" "$([ "$RC" -eq 0 ] && cmp -s "$file" "$R/first"; echo $?)"
printf '# Changelog\n\n## 1.2\n\nManual\n\n## [1.2]\n' > "$file"
cp "$file" "$R/first"
run_cl "$R" --version 1.2
check "reject ambiguous duplicate headings" "$([ "$RC" -ne 0 ] && cmp -s "$file" "$R/first"; echo $?)"

# --------------------------------------------------------------------------
# 13. Filtering, custom types, scope escaping and ref disambiguation
# --------------------------------------------------------------------------
R="$(new_repo filtered)"
commit "$R" 'chore: hidden'
printf '# Changelog\n\n## Unreleased\n\nDraft\n' > "$R/original"
cp "$R/original" "$R/CHANGELOG.md"
run_cl "$R"
check "filtered range preserves manual notes" "$([ "$RC" -eq 0 ] && cmp -s "$R/original" "$R/CHANGELOG.md"; echo $?)"
run_cl "$R" --include-chore --stdout
check "include filtered entries on request" "$(contains "$OUT" '### Other' && contains "$OUT" 'hidden'; echo $?)"
commit "$R" 'security(api)!: rotate tokens'
commit "$R" 'feat(<i>ui</i>): UI'
touch "$R/main"
run_cl "$R" --to main --stdout
check "branch and file with same name" "$([ "$RC" -eq 0 ] && contains "$OUT" 'rotate tokens'; echo $?)"
check "custom breaking type" "$(contains "$OUT" '### Breaking changes' && contains "$OUT" 'rotate tokens'; echo $?)"
check "escape scope HTML" "$(contains "$OUT" '**\<i\>ui\</i\>:** UI' && ! contains "$OUT" '<i>'; echo $?)"
git -C "$R" tag v1 HEAD~2
git -C "$R" tag v2
run_cl "$R" --to v2 --stdout
short="${OUT#*# Changelog}"
run_cl "$R" --to refs/tags/v2 --stdout
check "qualified tag matches short tag" "$(contains "$OUT" 'rotate tokens' && [ "$short" = "${OUT#*# Changelog}" ]; echo $?)"

# --------------------------------------------------------------------------
# 14. Reject incomplete options, partial history and failed writes
# --------------------------------------------------------------------------
commit "$R" 'fix: visible'
for opt in --from --to --version --output -o; do
  run_cl "$R" "$opt" --stdout
  check "$opt rejects following flag as value" "$([ "$RC" -ne 0 ] && contains "$OUT" 'needs a value' && cmp -s "$R/original" "$R/CHANGELOG.md"; echo $?)"
done
run_cl "$R" --version
check "missing value at end" "$([ "$RC" -ne 0 ] && contains "$OUT" 'needs a value'; echo $?)"
mkdir "$R/bin" "$R/folder" "$R/temp"
run_cl "$R" -o folder --force
check "reject output directory" "$([ "$RC" -ne 0 ] && [ -z "$(ls -A "$R/folder")" ]; echo $?)"

export REAL_GIT
REAL_GIT="$(command -v git)"
cat > "$R/bin/git" <<'SH'
#!/usr/bin/env bash
if [ "$1" = log ]; then
  printf '1234567\000feat: partial\000\000\000'
  exit 128
fi
exec "$REAL_GIT" "$@"
SH
chmod +x "$R/bin/git"
PATH="$R/bin:$PATH" TMPDIR="$R/temp" run_cl "$R"
check "partial git log fails without writes" "$([ "$RC" -ne 0 ] && contains "$OUT" 'git log failed' && cmp -s "$R/original" "$R/CHANGELOG.md" && [ -z "$(ls -A "$R/temp")" ]; echo $?)"
rm "$R/bin/git"
printf '#!/usr/bin/env bash\nexit 1\n' > "$R/bin/mv"
chmod +x "$R/bin/mv"
PATH="$R/bin:$PATH" run_cl "$R"
check "rename failure keeps original and cleans temp" "$([ "$RC" -ne 0 ] && cmp -s "$R/original" "$R/CHANGELOG.md" && ! compgen -G "$R/CHANGELOG.md.tmp.*" >/dev/null; echo $?)"

if MSYS=winsymlinks:nativestrict ln -s original "$R/link" 2>/dev/null && [ -L "$R/link" ]; then
  run_cl "$R" --force -o link
  check "refuse symlink even with force" "$([ "$RC" -ne 0 ] && [ -L "$R/link" ] && cmp -s "$R/original" "$R/CHANGELOG.md"; echo $?)"
  (cd "$R" && MSYS=winsymlinks:nativestrict bash -c '
    ln -s original "CHANGELOG.md.tmp.$$" && exec bash "$1"
  ' bash "$CHANGELOG_SH" 2>/dev/null)
  RC=$?
  check "ignore pre-existing PID symlink" "$([ "$RC" -eq 0 ] && [ ! -L "$R/CHANGELOG.md" ] && grep -q 'Draft' "$R/original" && grep -q 'visible' "$R/CHANGELOG.md"; echo $?)"
else
  printf 'SKIP native symlinks unavailable\n'
fi
file_mode() { stat -c '%a' "$1" 2>/dev/null || stat -f '%Lp' "$1"; }
chmod 600 "$R/CHANGELOG.md"
if [ "$(file_mode "$R/CHANGELOG.md")" = 600 ]; then
  run_cl "$R"
  check "retain private mode" "$([ "$RC" -eq 0 ] && [ "$(file_mode "$R/CHANGELOG.md")" = 600 ]; echo $?)"
  chmod 644 "$R/CHANGELOG.md"
  run_cl "$R" --force
  check "retain shared read mode with force" "$([ "$RC" -eq 0 ] && [ "$(file_mode "$R/CHANGELOG.md")" = 644 ]; echo $?)"
else
  printf 'SKIP POSIX permissions unavailable\n'
fi

# --------------------------------------------------------------------------
# 15. First-parent discovery and traversal, real shallow linked worktree
# --------------------------------------------------------------------------
R="$(new_repo parents)"
commit "$R" 'feat: baseline'
git -C "$R" tag base
git -C "$R" checkout -q -b side
commit "$R" 'feat: side only'
git -C "$R" tag side-tag
git -C "$R" checkout -q main
git -C "$R" merge -q --no-ff side -m 'Merge side'
commit "$R" 'fix: main only'
run_cl "$R" --first-parent --stdout
check "first-parent ignores side tag" "$(contains "$OUT" 'commits in base..HEAD'; echo $?)"
check "first-parent excludes side history" "$(contains "$OUT" 'main only' && ! contains "$OUT" 'side only'; echo $?)"
git clone -q --no-local --depth 1 "$R" "$TMPROOT/shallow"
run_cl "$TMPROOT/shallow" --stdout
check "shallow clone warning" "$(contains "$OUT" 'shallow clone detected' && contains "$OUT" 'main only'; echo $?)"
git -C "$TMPROOT/shallow" worktree add -q --detach "$TMPROOT/linked" HEAD
run_cl "$TMPROOT/linked" --stdout
check "shallow linked worktree warning" "$(contains "$OUT" 'shallow clone detected' && contains "$OUT" 'main only'; echo $?)"

# --------------------------------------------------------------------------
# 16. Markdown examples, release boundaries and ambiguous input
# --------------------------------------------------------------------------
R="$(new_repo markdown)"
commit "$R" 'fix: release patch'
file="$R/CHANGELOG.md"
cat > "$file" <<'MD'
# Changelog

## 1.0

Old docs

~~~md
## Unreleased
Example
~~~

REAL NOTES OF 1.0

## 0.9
Older
MD
sed -n '/^## 1.0/,$p' "$file" > "$R/history"
run_cl "$R"
check "tilde example preserves entire release history" "$([ "$RC" -eq 0 ] && grep -q 'release patch' "$file" && sed -n '/^## 1.0/,$p' "$file" | cmp -s - "$R/history"; echo $?)"

cat > "$R/intro" <<'MD'
# Changelog

```md
## Unreleased
Example
```

REAL INTRO

MD
cat "$R/intro" > "$file"
printf '## 1.0\nOld\n' >> "$file"
run_cl "$R"
check "backtick example remains in preamble" "$([ "$RC" -eq 0 ] && sed '/^## Unreleased - /,$d' "$file" | cmp -s - "$R/intro" && grep -q 'release patch' "$file"; echo $?)"
cp "$file" "$R/first"
run_cl "$R"
check "fenced examples survive repeated merges" "$([ "$RC" -eq 0 ] && cmp -s "$file" "$R/first"; echo $?)"

cat > "$file" <<'MD'
# Changelog

## Unreleased
   ````md
```
~~~~
```` text
## Unreleased
[example]: fake
---
  `````
Draft

[real]: keep
MD
run_cl "$R"
check "only a matching fence closes code and real references survive" "$([ "$RC" -eq 0 ] && grep -q 'release patch' "$file" && grep -q '^\[real\]: keep$' "$file" && ! grep -Eq 'fake|Draft|```' "$file"; echo $?)"

# Every refusal must leave the entire file intact and allow a standalone draft.
check_refusal() {
  local name="$1" reason="$2"
  shift 2
  cp "$file" "$R/first"
  run_cl "$R" "$@"
  if [ "$RC" -eq 1 ] && contains "$OUT" 'refusing to overwrite' &&
     contains "$OUT" "$reason" && cmp -s "$file" "$R/first" &&
     ! compgen -G "$file.tmp.*" >/dev/null; then
    run_cl "$R" --stdout "$@"
    if [ "$RC" -eq 0 ] && contains "$OUT" 'release patch' && cmp -s "$file" "$R/first"; then
      ok "$name"
      return
    fi
  fi
  bad "$name"
}

for heading in '  ## [1.0]' $'##\t[1.0]' '   ##   [1.0]'; do
  printf '# Changelog\n\n## Unreleased\nDraft\n\n%s\nREAL NOTES\n\n## 0.9\nOld\n' "$heading" > "$file"
  cp "$file" "$R/original"
  # The next heading must stay outside the generated bullet list.
  tail -n 5 "$file" | sed '1s/^  *#/#/' > "$R/history"
  run_cl "$R"
  check "keep top-level release starting with $heading" "$([ "$RC" -eq 0 ] && ! grep -q Draft "$file" && tail -n 5 "$file" | cmp -s - "$R/history"; echo $?)"
  cp "$file" "$R/first"
  run_cl "$R"
  check "stable update before $heading" "$([ "$RC" -eq 0 ] && cmp -s "$file" "$R/first"; echo $?)"
  run_cl "$R" --version 1.0
  check "replace normalized $heading in place" "$([ "$RC" -eq 0 ] && grep -q '^## \[1.0\] - ' "$file" && ! grep -q 'REAL NOTES' "$file" && grep -q '^Old$' "$file"; echo $?)"
  if [[ "$heading" == '  '* ]]; then
    cp "$R/original" "$file"
    run_cl "$R" --version 1.0
    check "replace original $heading in place" "$([ "$RC" -eq 0 ] && grep -q '^## \[1.0\] - ' "$file" && ! grep -q 'REAL NOTES' "$file" && grep -q '^Old$' "$file"; echo $?)"
  fi
done

# Check the entire history after a merge, then repeat the same operation.
check_history() {
  local name="$1" boundary="$2"
  shift 2
  sed -n "/^$boundary/,\$p" "$file" > "$R/history"
  run_cl "$R" "$@"
  if [ "$RC" -eq 0 ] && [ -s "$R/history" ] && grep -q 'release patch' "$file" &&
     sed -n "/^$boundary/,\$p" "$file" | cmp -s - "$R/history"; then
    cp "$file" "$R/first"
    run_cl "$R" "$@"
    if [ "$RC" -eq 0 ] && cmp -s "$file" "$R/first"; then
      ok "$name"
      return
    fi
  fi
  bad "$name"
}

printf '# Changelog\n\n## Unreleased\nDraft\n\n# 1.0\nREAL NOTES\n\n## 0.9\nOld\n' > "$file"
check_history "Parcel: an H1 ends replacement" '# 1\.0$'

cat > "$file" <<'MD'
# Changelog

## 1.0
REAL NOTES

- Example

  ```js
  foo()
  ```

## 0.9
Old
MD
check_history "insert before release with list example" '## 1\.0$'
check_refusal "do not replace across a list fence" 'list' --version 1.0
check_refusal "do not select a match beyond a list fence" 'list' --version 0.9

printf '# Changelog\n\n## Unreleased\n- Fix\n\nNew paragraph.\n\n  ```js\n  foo()\n  ```\n\n## 1.0\nOld\n' > "$file"
check_history "independent paragraph ends list before fence" '## 1\.0$'
printf '# Changelog\n\n## Unreleased\n- Fix\ncontinued\n  ## 1.0\nOld\n' > "$file"
check_refusal "lazy continuation does not end a list" 'list'
printf '# Changelog\n\n## Unreleased\n- Draft\n\n  ## [1.0]\nREAL NOTES\n' > "$file"
check_refusal "do not promote ambiguous list heading" 'list'
check_refusal "do not replace ambiguous list heading" 'list' --version 1.0

for tag in pre iframe div details textarea PRE script style code section; do
  printf '# Changelog\n\n## 1.0\n\n<%s>\n## Unreleased\n</%s>\n\nREAL NOTES\n\n## 0.9\nOld\n' "$tag" "$tag" > "$file"
  check_refusal "ignore apparent target inside <$tag>" 'HTML block at line 5'
done
# Structural tags can start a block even with more text or a partial tag.
for opening in '<section>Example' '<main>Examples' '<section><strong>Examples</strong>' \
               '<section>Welcome</section>' $'<nav\n  id="menu">'; do
  tag="${opening#<}"
  printf '# Changelog\n\n## 1.0\n\n%s\n## Unreleased\n</%s>\n\nREAL NOTES\n\n## 0.9\nOld\n' "$opening" "${tag%%[!a-z]*}" > "$file"
  check_refusal "ignore apparent target after ${opening%%$'\n'*}" 'HTML block at line 5'
done
for opening in '<pre>' '<code>' '<section>' '<section>Example'; do
  tag="${opening#<}"
  block="$(printf '%s\n~~~\n</%s>' "$opening" "${tag%%>*}")"
  printf '# Changelog\n\n## Unreleased\nDraft\n\n%s\n\n## 1.0\nREAL NOTES\n\n%s\n\n## 0.9\nOld\n' "$block" "$block" > "$file"
  check_refusal "never pair fence markers across $opening blocks" 'HTML block at line 6'
done

for intro in '<section>Welcome</section>' '<a href="x">docs</a>' 'See <code>example</code>.' \
             '<https://example.org>' '<user@example.org>' '<section-link>docs</section-link>'; do
  printf '# Changelog\n\n%s\n\n## 1.0\nOld\n' "$intro" > "$file"
  check_history "allow preamble with $intro" '## 1\.0$'
done

printf '# Changelog\n\n## Unreleased\nDraft\n\n## 1.0\n\n<release-notes title="A > B">\n~~~\n</release-notes>\n\nREAL NOTES\n' > "$file"
check_history "copy untouched history containing a standalone tag" '## 1\.0$'
check_refusal "do not replace across a standalone tag with attributes" 'HTML block' --version 1.0

printf '# Changelog\n\n## Unreleased\nDraft\n\n  ## [1.0]\n\n  ~~~md\n  hello\n  ~~~\n\nREAL NOTES\n\n## 0.9\nOld\n' > "$file"
tail -n 10 "$file" | sed '1s/^  ##/##/' > "$R/history"
run_cl "$R"
check "dedent the heading before its code can join the generated list" "$([ "$RC" -eq 0 ] && grep -q 'release patch' "$file" && tail -n 10 "$file" | cmp -s - "$R/history"; echo $?)"
cp "$file" "$R/first"
run_cl "$R"
check "dedented heading and code survive rerun" "$([ "$RC" -eq 0 ] && cmp -s "$file" "$R/first"; echo $?)"

if [ -n "$REAL_CHANGELOGS" ]; then
  cp "$REAL_CHANGELOGS/parcel.md" "$file" || exit 1
  check_history "Parcel 2.9.0 keeps 2.8.3 and older releases" '# \[2\.8\.3\]' --version 2.9.0
  for opening in '<code>' '<section>' '<section>Example'; do
    # Put apparent fences on either side of the real H1 release.
    tag="${opening#<}"
    awk -v opening="$opening" -v tag="${tag%%>*}" '
      /^# \[2\.8\.3\]|^## \[2\.8\.2\]/ {
        print opening "\n~~~\n</" tag ">\n"
        blocks++
      }
      /pull\/8719/ { found = 1 }
      { print }
      END { if (blocks != 2 || !found) exit 1 }
    ' "$REAL_CHANGELOGS/parcel.md" > "$file" || exit 1
    check_refusal "Parcel: preserve 2.8.3 and PR 8719 between $opening blocks" 'HTML block' --version 2.9.0
  done
  cp "$REAL_CHANGELOGS/sentry.md" "$file" || exit 1
  check_history "Sentry: refresh Unreleased above examples" '## 11\.27\.0$'
  cp "$REAL_CHANGELOGS/prisma.md" "$file" || exit 1
  check_history "Prisma: insert before examples" '## v8\.0\.0-rc\.28$'
fi

for boundary in $'[1.0]\n-----' $'[1.0]\n  ===' $'1.2\n---' $'- Fixed an issue\n---'; do
  printf '# Changelog\n\n## Unreleased\nDraft\n\n%s\nREAL NOTES\n\n## 0.9\nOld\n' "$boundary" > "$file"
  check_refusal "refuse possible Setext after ${boundary%%$'\n'*}" 'Setext underline at line 7'
done
printf '# Changelog\n\n## Unreleased\nDraft\n\n~~~md\nREAL NOTES\n\n## 0.9\nOld\n' > "$file"
check_refusal "refuse unclosed fence" 'unclosed code fence'

# Two list closers can look like a balanced top-level block hiding a release.
for marker in '~~~md' '~~~' '```md'; do
  cat > "$file" <<MD
# Changelog

## Unreleased
Draft

- $marker
  foo
  ${marker%md}

## 1.0
REAL NOTES

- $marker
  foo
  ${marker%md}

## 0.9
Old
MD
  check_refusal "refuse paired list fences ($marker)" 'list'
done
printf '# Changelog\n\n## Unreleased\n1) ```md\n   x\n   ```\n## 1.0\nOld\n' > "$file"
check_refusal "refuse ordered list fence" 'list'
printf '# Changelog\n\n## Unreleased\n* Example\n  ~~~\n## 1.0\nOld\n~~~\n' > "$file"
check_refusal "refuse possible list continuation fence" 'list'

for indent in '  ' '   '; do
  cat > "$file" <<MD
# Changelog

## 1.0
- Migration
${indent}## Unreleased
  Example

REAL NOTES OF 1.0

## 0.9
Old
MD
  check_refusal "refuse nested target (${#indent} spaces)" 'list'
done
printf '# Changelog\n\n## 1.0\n1. Migration\n\n   ##\t[Unreleased] - old\n\nREAL NOTES\n' > "$file"
check_refusal "blank line does not end a possible list" 'list'

cat > "$file" <<'MD'
# Changelog

## 1.0

<!--
## Unreleased
placeholder
-->

REAL NOTES

## 0.9
Old
MD
check_refusal "refuse headings in HTML comments" 'HTML comment'
printf '# Changelog\n\n<!-- note -->\n\n## Unreleased\nDraft\n\n~~~md\n<!--\n## Unreleased\n~~~\n\n## 1.0\nOld\n' > "$file"
run_cl "$R"
check "allow single-line comments and fenced HTML examples" "$([ "$RC" -eq 0 ] && grep -q '^<!-- note -->$' "$file" && ! grep -q Draft "$file" && grep -q '^Old$' "$file"; echo $?)"

cat > "$R/intro" <<'MD'
# Changelog

Check [docs][pkg\]]

MD
cat > "$R/links" <<'MD'
[pkg\]]: /REAL

[ok]: /other
MD
cat "$R/intro" > "$file"
printf '## Unreleased\nDraft\n\n' >> "$file"
cat "$R/links" >> "$file"
run_cl "$R"
check "preserve preamble and escaped reference block" "$([ "$RC" -eq 0 ] && ! grep -q Draft "$file" && head -n 4 "$file" | cmp -s - "$R/intro" && tail -n 3 "$file" | cmp -s - "$R/links"; echo $?)"
cp "$file" "$R/first"
run_cl "$R"
check "escaped reference round trip" "$([ "$RC" -eq 0 ] && cmp -s "$file" "$R/first"; echo $?)"
printf '%s\n' '[pkg]: /path\(1\)' > "$R/links"
printf '# Changelog\n\n## Unreleased\nDraft\n\n' > "$file"
cat "$R/links" >> "$file"
run_cl "$R"
check "preserve escaped parentheses in link destination" "$([ "$RC" -eq 0 ] && tail -n 1 "$file" | cmp -s - "$R/links"; echo $?)"
printf '# Changelog\n\n## Unreleased\nDraft\n\n[two\nlines]: /REAL\n\n[ok]: /other\n' > "$file"
check_refusal "refuse multiline reference label" 'link label'

cp "$file" "$R/first"
run_cl "$R" --version '  ' --force
check "blank version rejected before writing" "$([ "$RC" -eq 1 ] && contains "$OUT" 'needs a value' && cmp -s "$file" "$R/first"; echo $?)"

# --------------------------------------------------------------------------
# 17. Inline code in generated bullets
# --------------------------------------------------------------------------
R="$(new_repo inline)"
commit "$R" 'fix: ```foo``` now works'
file="$R/CHANGELOG.md"
run_cl "$R"
check "generate triple-backtick inline code" "$([ "$RC" -eq 0 ] && grep -Fq -- '- ```foo``` now works' "$file"; echo $?)"
cp "$file" "$R/first"
run_cl "$R"
check "regenerate triple-backtick inline code" "$([ "$RC" -eq 0 ] && cmp -s "$file" "$R/first"; echo $?)"

for desc in '~~~foo~~~ now works' '~~~ fences'; do
  R="$(new_repo "tilde-$desc")"
  commit "$R" "fix: $desc"
  file="$R/CHANGELOG.md"
  run_cl "$R"
  check "escape leading tilde in $desc" "$([ "$RC" -eq 0 ] && grep -Fq -- "- \\$desc" "$file"; echo $?)"
  cp "$file" "$R/first"
  run_cl "$R"
  check "regenerate $desc" "$([ "$RC" -eq 0 ] && cmp -s "$file" "$R/first"; echo $?)"
done

# --------------------------------------------------------------------------
# 18. Signature diagnostics must never become part of a hash
# --------------------------------------------------------------------------
R="$(new_repo signatures)"
commit "$R" 'fix: signed entry'
# An invalid signature triggers a diagnostic without needing a signing key.
signed="$(git -C "$R" cat-file commit HEAD | sed '/^committer /a\
gpgsig -----BEGIN PGP SIGNATURE-----\
 invalid\
 -----END PGP SIGNATURE-----
' | git -C "$R" hash-object -w -t commit --stdin)"
git -C "$R" config --local log.showSignature true
run_cl "$R" --to "$signed" --stdout
short="$(git -C "$R" rev-parse --short "$signed")"
check "log.showSignature leaves hash intact" "$([ "$RC" -eq 0 ] && contains "$OUT" "signed entry (\`$short\`)"; echo $?)"

# Optional full clone for the real sample. Keep the supplied repository read-only.
if [ -n "$REQUESTS_REPO" ]; then
  R="$TMPROOT/requests"
  sample="$SCRIPT_DIR/../examples/CHANGELOG-requests-v2.34.0.sample.md"
  if git clone -q --shared --no-checkout "$REQUESTS_REPO" "$R" &&
     git -C "$R" config --local log.showSignature true &&
     git -C "$R" config --local core.abbrev 8 &&
     (cd "$R" && bash "$CHANGELOG_SH" --from v2.33.0 --to v2.34.0 --version 2.34.0 --stdout) > "$TMPROOT/actual" &&
     sed -n '/^# Changelog$/,$p' "$sample" > "$TMPROOT/expected" &&
     sed "s/^## 2\.34\.0 - $(date +%Y-%m-%d)$/## 2.34.0 - 2026-12-14/" "$TMPROOT/actual" | cmp -s - "$TMPROOT/expected"; then
    ok "Requests sample with log.showSignature=true"
  else
    bad "Requests sample with log.showSignature=true"
  fi
else
  printf 'SKIP set REQUESTS_REPO to test the real Requests sample\n'
fi

# --------------------------------------------------------------------------
printf '\n%d passed, %d failed\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]
