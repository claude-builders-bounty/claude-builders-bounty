#!/usr/bin/env bash
#
# changelog.sh - generate a structured CHANGELOG.md from git history.
#
# Parses Conventional Commits (type, scope, "!" breaking marker, BREAKING
# CHANGE footer) with a keyword fallback for plain commit messages. The
# output follows the Keep a Changelog format (Added / Fixed / Changed /
# Removed, plus a Breaking changes section).
#
# Dependencies: bash >= 3.2, git, coreutils (date, tr, mv).
#
set -euo pipefail

VERSION="Unreleased"
FROM_REF=""
TO_REF="HEAD"
OUT_FILE="CHANGELOG.md"
STDOUT_ONLY=0
FORCE=0
INCLUDE_MERGES=0
INCLUDE_CHORE=0
FIRST_PARENT=0

usage() {
  cat <<'USAGE'
changelog.sh - generate a structured CHANGELOG.md from git history.

Usage:
  bash changelog.sh [options]

Options:
  --from <ref>        Starting ref (exclusive). Default: most recent tag
                      reachable from --to (HEAD by default). If the repo
                      has no tags, the whole history is used.
  --to <ref>          Ending ref. Default: HEAD. If --to names a tag, the
                      range ends at that tag and the base defaults to the
                      previous tag.
  --first-parent      Follow only the first parent for tag discovery and
                      history (useful when side-branch tags pollute the
                      default tag pick).
  --version <name>    Version label for the section header.
                      Default: "Unreleased".
  -o, --output <file> Output file. Default: ./CHANGELOG.md
  --stdout            Print to stdout instead of writing a file.
  --force             Overwrite the output file instead of merging into
                      an existing changelog.
  --include-merges    Include merge commits (always listed under "Changed").
  --include-chore     Include chore/ci/build/test/style commits (under "Other").
  -h, --help          Show this help.

Existing changelogs are preserved: the section for --version is replaced
(older releases are kept). If the target file exists but does not look
like a changelog, the script refuses to write unless --force is given.
The file is written atomically (temp file + rename).
USAGE
}

die() { echo "changelog.sh: $*" >&2; exit 1; }

while [ $# -gt 0 ]; do
  case "$1" in
    --from)           FROM_REF="${2:?--from needs a value}"; shift 2 ;;
    --to)             TO_REF="${2:?--to needs a value}"; shift 2 ;;
    --version)        VERSION="${2:?--version needs a value}"; shift 2 ;;
    -o|--output)      OUT_FILE="${2:?--output needs a value}"; shift 2 ;;
    --stdout)         STDOUT_ONLY=1; shift ;;
    --force)          FORCE=1; shift ;;
    --include-merges) INCLUDE_MERGES=1; shift ;;
    --include-chore)  INCLUDE_CHORE=1; shift ;;
    --first-parent)   FIRST_PARENT=1; shift ;;
    -h|--help)        usage; exit 0 ;;
    *) echo "changelog.sh: unknown option '$1' (try --help)" >&2; exit 1 ;;
  esac
done

git rev-parse --git-dir >/dev/null 2>&1 || die "not inside a git repository"
REPO_ROOT="$(git rev-parse --show-toplevel)"
cd "$REPO_ROOT"

GIT_DIR_PATH="$(git rev-parse --absolute-git-dir 2>/dev/null || git rev-parse --git-dir)"
if [ -f "${GIT_DIR_PATH}/shallow" ]; then
  echo "changelog.sh: warning: shallow clone detected - history may be incomplete." >&2
  echo "changelog.sh: warning: run 'git fetch --unshallow' (or deepen with 'git fetch --depth=<n>') for a complete changelog." >&2
fi

# Validate the end ref FIRST: the base tag is computed relative to it.
git rev-parse --verify --quiet "${TO_REF}^{commit}" >/dev/null \
  || die "ref '${TO_REF}' not found"

DESCRIBE_ARGS=(describe --tags --abbrev=0)
if [ "$FIRST_PARENT" -eq 1 ]; then
  DESCRIBE_ARGS+=(--first-parent)
fi

if [ -z "$FROM_REF" ]; then
  BASE_REF="$TO_REF"
  # If --to names a tag itself, describe from its parent so the range
  # ends AT that tag (base = previous tag). Exact tag-name match only:
  # rev-parse would also resolve "refs/tags/v1^"-style peeling.
  if [ -n "$(git tag --list "$TO_REF")" ]; then
    BASE_REF="${TO_REF}^"
  fi
  FROM_REF="$(git "${DESCRIBE_ARGS[@]}" "$BASE_REF" 2>/dev/null || true)"
  if [ -z "$FROM_REF" ]; then
    echo "changelog.sh: warning: no git tags found - using the full history" >&2
    echo "changelog.sh: note: a tag on a merged side branch can make the range empty;" >&2
    echo "changelog.sh: note: try --from <older-tag> or --first-parent." >&2
  fi
fi

if [ -n "$FROM_REF" ]; then
  git rev-parse --verify --quiet "${FROM_REF}^{commit}" >/dev/null \
    || die "ref '${FROM_REF}' not found"
  RANGE="${FROM_REF}..${TO_REF}"
else
  RANGE="${TO_REF}"
fi
echo "changelog.sh: commits in ${RANGE}" >&2

LOG_OPTS=()
if [ "$INCLUDE_MERGES" -eq 0 ]; then
  LOG_OPTS+=(--no-merges)
fi
if [ "$FIRST_PARENT" -eq 1 ]; then
  LOG_OPTS+=(--first-parent)
fi

added=(); fixed=(); changed=(); removed=(); other=(); breaking=()
commit_count=0

lower() { printf '%s' "$1" | tr '[:upper:]' '[:lower:]'; }

# Neutralize HTML tags/comments so subjects cannot break Markdown rendering.
sanitize() {
  local s="$1"
  s="${s//</\\<}"
  s="${s//>/\\>}"
  printf '%s' "$s"
}

# Keyword fallback for plain (non-conventional) messages. Also retries after
# stripping a "prefix:" or "prefix(scope):" lead-in ("sessions: fix ...").
classify_plain() {
  local text="$1"
  local word
  scope=""
  if [[ "$text" =~ ^[A-Za-z][A-Za-z0-9_.-]*(\([^\)]*\))?:[[:space:]]+(.+)$ ]]; then
    text="${BASH_REMATCH[2]}"
  fi
  word="${text%% *}"
  word="$(lower "$word" | tr -cd 'a-z')"
  case "$word" in
    add|adds|adding|feature|features|new|introduce|introduces|introduced)
      category="Added" ;;
    fix|fixes|fixed|fixing|patch|patches|patched|hotfix|repair|repairs|repaired|repairing|correct|corrects|corrected|correcting|prevent|prevents|prevented|preventing|preserve|preserves|preserved|preserving|port|ports|ported|porting)
      category="Fixed" ;;
    remove|removes|removing|delete|deletes|deleted|deleting|drop|drops|dropped|dropping|disable|disables|disabled|disabling)
      category="Removed" ;;
    *)
      category="Changed" ;;
  esac
}

# True only for an exact "BREAKING CHANGE:" / "BREAKING-CHANGE:" footer token
# at the start of a body line (Conventional Commits). No grep/pipe: bash
# matching only, so pipefail/SIGPIPE can never flip the result.
body_is_breaking() {
  local body="$1"
  local line
  while IFS= read -r line || [ -n "$line" ]; do
    if [[ "$line" =~ ^BREAKING[[:space:]-]CHANGE: ]]; then
      return 0
    fi
  done <<<"$body"
  return 1
}

# Fields are NUL-separated (%x00) and read with read -d '': commit messages
# cannot contain NUL, so \x1e/\x1f-in-body corruption and truncation are
# impossible. Variables cannot hold NUL, hence the stream approach.
while IFS= read -r -d '' hash \
   && IFS= read -r -d '' subject \
   && IFS= read -r -d '' body \
   && IFS= read -r -d '' parents; do
  # git log --pretty=format: inserts a newline BETWEEN records; strip it
  # from the hash so entries render on one line.
  NL=$'\n'
  hash="${hash#"$NL"}"

  commit_count=$((commit_count + 1))

  category=""; scope=""; desc="$subject"; is_breaking=0
  is_merge=0
  if [[ "$parents" == *" "* ]]; then
    is_merge=1
  fi

  if [ "$is_merge" -eq 1 ]; then
    # Merge commits always go under Changed (see --include-merges).
    category="Changed"
  elif [[ "$subject" =~ ^([a-zA-Z]+)(\(([^\)]*)\))?(!)?:[[:space:]]*(.+)$ ]]; then
    ctype="$(lower "${BASH_REMATCH[1]}")"
    case "$ctype" in
      feat|add|feature|features|fix|fixes|bugfix|remove|removes|delete|deletes|chore|ci|build|test|tests|style|perf|refactor|revert|docs|doc)
        scope="${BASH_REMATCH[3]}"
        desc="${BASH_REMATCH[5]}"
        if [ -n "${BASH_REMATCH[4]}" ]; then
          is_breaking=1
        fi
        case "$ctype" in
          feat|add|feature|features)           category="Added" ;;
          fix|fixes|bugfix)                    category="Fixed" ;;
          remove|removes|delete|deletes)       category="Removed" ;;
          chore|ci|build|test|tests|style)     category="Other" ;;
          *)                                   category="Changed" ;;
        esac
        ;;
      *)
        # Unknown "word:" lead-in is not a Conventional type: plain fallback.
        classify_plain "$subject"
        ;;
    esac
  else
    classify_plain "$subject"
  fi

  if body_is_breaking "$body"; then
    is_breaking=1
  fi

  safe_desc="$(sanitize "$desc")"
  entry="- "
  if [ -n "$scope" ]; then
    entry+="**${scope}:** "
  fi
  entry+="${safe_desc} (\`${hash}\`)"

  case "$category" in
    Added)   added+=("$entry") ;;
    Fixed)   fixed+=("$entry") ;;
    Removed) removed+=("$entry") ;;
    Changed) changed+=("$entry") ;;
    Other)
      if [ "$INCLUDE_CHORE" -eq 1 ]; then
        other+=("$entry")
      fi
      ;;
  esac

  # Breaking changes are collected regardless of the chore filter and of the
  # per-category counts (a "chore!:" commit is still breaking).
  if [ "$is_breaking" -eq 1 ]; then
    breaking+=("$entry")
  fi
done < <(git log --reverse "${LOG_OPTS[@]}" "$RANGE" \
           --pretty=format:"%h%x00%s%x00%b%x00%p%x00")

if [ "$commit_count" -eq 0 ]; then
  echo "changelog.sh: no commits in range - nothing to do" >&2
  exit 0
fi

TODAY="$(date +%Y-%m-%d)"

section="## ${VERSION} - ${TODAY}"

if [ "${#breaking[@]}" -gt 0 ]; then
  section+="

### Breaking changes

$(printf '%s\n' "${breaking[@]}")"
fi

append_section() {
  local title="$1"; shift
  local items=("$@")
  if [ "${#items[@]}" -gt 0 ]; then
    section+="

### ${title}

$(printf '%s\n' "${items[@]}")"
  fi
}

append_section "Added"   ${added[@]+"${added[@]}"}
append_section "Fixed"   ${fixed[@]+"${fixed[@]}"}
append_section "Changed" ${changed[@]+"${changed[@]}"}
append_section "Removed" ${removed[@]+"${removed[@]}"}
append_section "Other"   ${other[@]+"${other[@]}"}

if [ "$STDOUT_ONLY" -eq 1 ]; then
  printf '# Changelog\n\n%s\n' "$section"
  exit 0
fi

# --- File output: never destroy previous releases -------------------------
tmp_file="${OUT_FILE}.tmp.$$"
trap 'rm -f "$tmp_file"' EXIT

if [ ! -f "$OUT_FILE" ]; then
  printf '# Changelog\n\n%s\n' "$section" > "$tmp_file"
elif [ "$FORCE" -eq 1 ]; then
  printf '# Changelog\n\n%s\n' "$section" > "$tmp_file"
else
  looks_like_changelog=0
  while IFS= read -r line || [ -n "$line" ]; do
    if [ "$line" = "# Changelog" ]; then
      looks_like_changelog=1
      break
    fi
  done < "$OUT_FILE"
  if [ "$looks_like_changelog" -ne 1 ]; then
    die "refusing to overwrite '${OUT_FILE}': it exists but does not look like a changelog (no '# Changelog' header). Use --force to overwrite anyway."
  fi

  merged=""
  in_version_section=0
  inserted=0
  while IFS= read -r line || [ -n "$line" ]; do
    if [[ "$line" == "## "* ]]; then
      if [[ "$line" == "## ${VERSION} - "* || "$line" == "## ${VERSION}" ]]; then
        in_version_section=1
        continue
      fi
      in_version_section=0
    fi
    if [ "$in_version_section" -eq 1 ]; then
      continue
    fi
    if [ "$inserted" -eq 0 ] && [ "$line" = "# Changelog" ]; then
      merged+="# Changelog"$'\n\n'"${section}"$'\n'
      inserted=1
      continue
    fi
    merged+="${line}"$'\n'
  done < "$OUT_FILE"
  if [ "$inserted" -eq 0 ]; then
    # No "# Changelog" header line found (should not happen): prepend.
    merged="${section}"$'\n\n'"${merged}"
  fi
  printf '%s' "$merged" > "$tmp_file"
fi

mv "$tmp_file" "$OUT_FILE"
trap - EXIT
echo "changelog.sh: wrote ${OUT_FILE} (${commit_count} commits, ${#breaking[@]} breaking)" >&2