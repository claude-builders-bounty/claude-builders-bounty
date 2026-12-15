#!/usr/bin/env bash
#
# changelog.sh - generate a structured CHANGELOG.md from git history.
#
# Parses Conventional Commits (type, scope, "!" breaking marker, BREAKING
# CHANGE footer) with a keyword fallback for plain commit messages. The
# output is inspired by Keep a Changelog (Added / Fixed / Changed /
# Removed, plus a Breaking changes section).
#
# Dependencies: bash >= 3.2, git, awk, date, tr, mktemp, chmod, stat, rm, mv.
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

A matching ## version or ## [version] section (including manual notes)
is replaced in place. New versions go after the introduction. No entries
means no write. Use --force only to replace the entire regular file.
USAGE
}

die() { echo "changelog.sh: $*" >&2; exit 1; }

while [ $# -gt 0 ]; do
  case "$1" in
    --from|--to|--version|-o|--output)
      case "${2-}" in
        ""|-*|*$'\n'*|*$'\r'*) die "$1 needs a value" ;;
      esac
      case "$1" in
        --from)      FROM_REF="$2" ;;
        --to)        TO_REF="$2" ;;
        --version)
          VERSION="${2#"${2%%[![:space:]]*}"}"
          VERSION="${VERSION%"${VERSION##*[![:space:]]}"}"
          [ -n "$VERSION" ] || die "$1 needs a value" ;;
        -o|--output) OUT_FILE="$2" ;;
      esac
      shift 2 ;;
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

if [[ "$STDOUT_ONLY" == 0 && ( -L "$OUT_FILE" || ( -e "$OUT_FILE" && ! -f "$OUT_FILE" ) ) ]]; then
  die "output must be a regular file: '$OUT_FILE'"
fi

if [ "$(git rev-parse --is-shallow-repository)" = true ]; then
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
  if git show-ref --verify --quiet "refs/tags/${TO_REF#refs/tags/}"; then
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

# Store regular expressions outside [[ ... ]] for Bash 3.2's parser.
prefix_re='^[A-Za-z][A-Za-z0-9_.-]*(\([^)]*\))?:[[:space:]]+(.+)$'
subject_re='^([A-Za-z][A-Za-z0-9_.-]*)(\(([^)]*)\))?(!)?:[[:space:]]*(.+)$'
breaking_re='^BREAKING[ -]CHANGE:'
tilde_fence_re='^[[:blank:]]*(([-+*]|[0-9]+[.)])[[:blank:]]+)*~~~'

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
  if [[ "$text" =~ $prefix_re ]]; then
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
    if [[ "$line" =~ $breaking_re ]]; then
      return 0
    fi
  done <<<"$body"
  return 1
}

# Check git's exit status before parsing even the first NUL-separated record.
# Process substitution would silently accept partial output on failure.
tmp_file=""
log_file="$(mktemp "${TMPDIR:-/tmp}/changelog-log.XXXXXXXX")"
cleanup() {
  rm -f -- "$log_file"
  if [ -n "$tmp_file" ]; then rm -f -- "$tmp_file"; fi
}
trap cleanup EXIT
# Signature diagnostics would otherwise precede the hash in signed records.
git log --no-show-signature --reverse ${LOG_OPTS[@]+"${LOG_OPTS[@]}"} \
  --pretty=format:"%h%x00%s%x00%b%x00%p%x00" "$RANGE" -- > "$log_file" \
  || die "git log failed for $RANGE"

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
  elif [[ "$subject" =~ $subject_re ]]; then
    ctype="$(lower "${BASH_REMATCH[1]}")"
    if [ -n "${BASH_REMATCH[4]}" ]; then
      is_breaking=1
    fi
    case "$ctype" in
      feat|add|feature|features|fix|fixes|bugfix|remove|removes|delete|deletes|chore|ci|build|test|tests|style|perf|refactor|revert|docs|doc)
        scope="${BASH_REMATCH[3]}"
        desc="${BASH_REMATCH[5]}"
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
    entry+="**$(sanitize "$scope"):** "
  elif [[ "$safe_desc" =~ $tilde_fence_re ]]; then
    # Escape only the first tilde of a fence at the start of list content.
    safe_desc="${safe_desc/\~/\\~}"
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
done < "$log_file"

if [ "$commit_count" -eq 0 ]; then
  echo "changelog.sh: no commits in range - nothing to do" >&2
  exit 0
fi
if (( ${#added[@]} + ${#fixed[@]} + ${#changed[@]} + ${#removed[@]} +
      ${#other[@]} + ${#breaking[@]} == 0 )); then
  echo "changelog.sh: all commits filtered - nothing to do" >&2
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

# Match literal labels (including dots and other regex metacharacters).
# Read the draft on stdin so awk does not reinterpret backslashes in it.
merge_changelog() {
  local source="$OUT_FILE"
  # A bare name like a=b would otherwise be an awk variable assignment.
  case "$source" in
    */*) ;;
    *=*) source="./$source" ;;
  esac
  # Git Bash gawk otherwise strips CR before we can detect CRLF.
  VERSION="$VERSION" awk -v BINMODE=3 '
    function matches(text, label) {
      return text == label || index(text, label " - ") == 1
    }
    function refuse(reason, number) {
      print "changelog.sh: " reason " at line " number > "/dev/stderr"
      failed = 1
      exit 1
    }
    function target(text) {
      return matches(text, "## " version) || matches(text, "## [" version "]")
    }
    function fence_marker(text, marker) {
      if (!match(text, /^(```+|~~~+)/)) return ""
      marker = substr(text, 1, RLENGTH)
      # A backtick in the info string rules out a backtick fence.
      if (substr(marker, 1, 1) == "`" && index(substr(text, RLENGTH + 1), "`")) return ""
      return marker
    }
    function protect_tail(reason, number) {
      # Only skip parsing if the entire remaining text will be copied.
      # A later apparent match would make that decision unsafe.
      if (!number) number = FNR
      if (!first || (start && !stop)) refuse(reason, number)
      opaque = reason
      opened = number
    }
    BEGIN {
      version = ENVIRON["VERSION"]
      # CommonMark 0.31.2, HTML blocks of type 6 (including closing tags).
      block_tag = "^[ \t]*</?(address|article|aside|base|basefont|blockquote|body|" \
        "caption|center|col|colgroup|dd|details|dialog|dir|div|dl|dt|fieldset|" \
        "figcaption|figure|footer|form|frame|frameset|h[1-6]|head|header|hr|html|" \
        "iframe|legend|li|link|main|menu|menuitem|nav|noframes|ol|optgroup|option|" \
        "p|param|search|section|summary|table|tbody|td|tfoot|th|thead|title|tr|" \
        "track|ul)([ \t>]|/>|$)"
    }
    FILENAME == "-" { draft[++size] = $0; next }
    {
      if (sub(/\r$/, "") && FNR == 1) cr = "\r"
      lines[FNR] = $0
      # Inspect top-level Markdown without altering the original lines.
      line = $0
      sub(/^ ? ? ?/, "", line)
      sub(/^##[ \t]+/, "## ", line)
      # A type 6 block ends at a blank line, even if the tag closed earlier.
      # Only a continuation can hide a heading or fence on another line.
      if (pending_html && /[^ \t]/) protect_tail("HTML block", pending_html)
      pending_html = 0
      if (opaque) {
        if (target(line)) refuse(opaque " at line " opened " before possible version heading", FNR)
        next
      }
      if (fence != "") {
        # Same marker, at least the opening length, no trailing text.
        if (index(line, fence) == 1 && line ~ /^(`+|~+)[ \t]*$/) fence = ""
        next
      }
      # A new paragraph at the left margin ends a list. A blank
      # line alone does not, and lazy continuations need no indent.
      if (/^[^ \t]/ && lines[FNR - 1] !~ /[^ \t]/) possible_list = 0
      content = line
      if (line ~ /^([-+*]|[0-9]+[.)])([ \t]|$)/) {
        possible_list = 1
        sub(/^(([-+*]|[0-9]+[.)])[ \t]+)+/, "", content)
        if (fence_marker(content) != "") {
          protect_tail("code fence in a list")
          next
        }
      }
      nested = possible_list && /^  /
      marker = fence_marker(line)
      if (marker != "") {
        if (nested) protect_tail("possible list continuation fence")
        else {
          fence = marker
          opened = FNR
        }
        next
      }
      # HTML blocks can hide both headings and apparent fence markers.
      # Also catch standalone opening tags, allowing > in quoted attributes.
      html = tolower(content)
      if (html ~ /^[ \t]*<\/?(pre|iframe|div|details|textarea|script|style)([ \t>]|\/>|$)/ ||
          html ~ /^[ \t]*<[a-z][a-z0-9-]*([ \t]([^<>"\047]|"[^"]*"|\047[^\047]*\047)*)?\/?>[ \t]*$/) {
        protect_tail("HTML block")
        next
      }
      if (html ~ block_tag) pending_html = FNR
      # A multiline comment could contain a template with apparent headings.
      comment = line
      gsub(/\\./, "_", comment)
      if (sub(/^.*<!--/, "", comment) && !index(comment, "-->"))
        refuse("multiline HTML comment", FNR)
      if (!header && $0 == "# Changelog") {
        header = FNR
        possible_list = 0
        next
      }
      if (!header) next
      # An underline could start another release. Never discard it as notes.
      if (FNR > header + 1 && line ~ /^(=+|-+)[ \t]*$/ && lines[FNR - 1] ~ /[^ \t]/)
        refuse("possible Setext underline", FNR)
      # An H1 also ends a release, but only H2s are replaceable.
      if (line ~ /^##?([ \t]|$)/) {
        if (!nested) possible_list = 0
        if (!first) first = FNR
        if (start && !stop) stop = FNR
        if (nested) in_list[FNR] = 1
        refs = 0
        if (target(line)) {
          if (nested) refuse("version heading may be inside a list", FNR)
          if (start) refuse("duplicate version heading", FNR)
          start = FNR
          if (matches(line, "## [" version "]"))
            draft[1] = "## [" version "]" substr(draft[1], length(version) + 4)
        }
      }
      # Keep the reference block after the last release, including titles.
      if (!refs && line ~ /^\[/) {
        label = line
        gsub(/\\./, "_", label)
        if (!index(label, "]")) refuse("possible multiline link label", FNR)
        if (label ~ /^\[[^]]+\]:/) refs = FNR
      }
    }
    END {
      if (failed) exit 1
      if (fence != "") refuse("unclosed code fence", opened)
      if (!header) {
        print "changelog.sh: missing # Changelog header" > "/dev/stderr"
        exit 1
      }
      ORS = cr "\n"
      end = FNR + 1
      if (!refs) refs = end
      if (!first) first = refs
      if (!start) start = stop = first
      if (!stop) stop = refs
      # Two spaces would attach the next heading to the last draft bullet.
      if (in_list[stop]) refuse("boundary heading may be inside a list", stop)
      sub(/^  +#/, "#", lines[stop])
      for (i = 1; i < start; i++) print lines[i]
      if (lines[start - 1] != "") print ""
      for (i = 1; i <= size; i++) print draft[i]
      if (stop < end) print ""
      for (i = stop; i < end; i++) print lines[i]
    }
  ' - "$source" <<< "$section"
}

tmp_file="$(mktemp "${OUT_FILE}.tmp.XXXXXXXX")"
if [ ! -f "$OUT_FILE" ] || [ "$FORCE" -eq 1 ]; then
  printf '# Changelog\n\n%s\n' "$section" > "$tmp_file"
else
  merge_changelog > "$tmp_file" \
    || die "refusing to overwrite '$OUT_FILE': use --stdout to review the draft"
fi

if [ -f "$OUT_FILE" ]; then
  # GNU chmod supports --reference. BSD/macOS stat uses -f for the mode.
  if ! chmod --reference="$OUT_FILE" "$tmp_file" 2>/dev/null; then
    mode="$(stat -f '%Lp' "$OUT_FILE")"
    chmod "$mode" "$tmp_file"
  fi
fi
mv -- "$tmp_file" "$OUT_FILE"
tmp_file=""
echo "changelog.sh: wrote ${OUT_FILE} (${commit_count} commits, ${#breaking[@]} breaking)" >&2
