#!/usr/bin/env bash
#
# test.sh — proves CLAUDE.md and skeleton/ agree, in both directions.
#
# Structural checks (no dependencies) run always. Runtime checks
# (node --test, tsc, eslint, next build) run only when skeleton/node_modules
# exists, i.e. after `cd skeleton && pnpm install`.
#
# Usage: bash test.sh
set -u
cd "$(dirname "$0")"

DOC="CLAUDE.md"
SKEL="skeleton"
RESULTS=$(mktemp)
trap 'rm -f "$RESULTS"' EXIT

ok()  { printf 'ok   %s\n' "$1" | tee -a "$RESULTS"; }
bad() { printf 'BAD  %s\n' "$1" | tee -a "$RESULTS"; }

# ---------------------------------------------------------------------------
# 1. The doc exists and carries the sections the brief demands.
# ---------------------------------------------------------------------------
if [ -f "$DOC" ]; then ok "CLAUDE.md exists"; else bad "CLAUDE.md exists"; fi

for section in \
  "Stack & versions" \
  "Dev commands" \
  "Folder structure" \
  "Naming conventions" \
  "SQL & migration conventions" \
  "Component patterns" \
  "Environment & config" \
  "Testing" \
  "What we don't do" \
  "The Turso swap"
do
  if grep -q "^## $section" "$DOC" 2>/dev/null; then
    ok "section present: $section"
  else
    bad "section present: $section"
  fi
done

# ---------------------------------------------------------------------------
# 2. Every repo path the doc references exists in the skeleton.
# ---------------------------------------------------------------------------
gitignored() { grep -qF "$1" "$SKEL/.gitignore" 2>/dev/null; }

check_path() {
  tok="$1"

  # Scoped package names (@libsql/client) are not repo paths; @/... is.
  case "$tok" in
    @*) case "$tok" in @/*) : ;; *) return ;; esac ;;
  esac

  # Normalize: strip ./, the @/ alias marker, leading /, trailing /.
  p="$tok"
  p="${p#./}"
  p="${p#@}"
  p="${p#/}"
  t="$p"
  while [ "${t%/}" != "$t" ]; do t="${t%/}"; done
  p="$t"

  [ -z "$p" ] && return   # bare "@/" or "/" — prose, not a path

  # Runtime artifacts and local env files exist by convention, not in git.
  case "$p" in
    data|data/*)
      if gitignored "data"; then ok "path (gitignored): $tok"; else bad "path (gitignored): $tok"; fi
      return ;;
    .env)
      if gitignored ".env"; then ok "path (gitignored): $tok"; else bad "path (gitignored): $tok"; fi
      return ;;
    node_modules|node_modules/*|.next|.next/*)
      if gitignored "$p"; then ok "path (gitignored): $tok"; else bad "path (gitignored): $tok"; fi
      return ;;
  esac

  # Conceptual references, not repo paths.
  case "$p" in
    process.env|console.log|index.ts|pages) return ;;
  esac

  # Bare extension mentions (`.ts`, `.sql`, ...) are prose, not paths.
  if [ "${#p}" -le 6 ]; then
    case "$p" in .*) return ;; esac
  fi

  # Placeholder pattern, e.g. migrations/NNNN_slug.sql
  case "$p" in
    *NNNN*)
      case "$p" in */*) d="${p%%/*}" ;; *) d="migrations" ;; esac
      if [ -d "$SKEL/$d" ] && ls "$SKEL/$d" 2>/dev/null | grep -qE '^[0-9]{4}_[a-z0-9_]+\.sql$'; then
        ok "path pattern: $tok"
      else
        bad "path pattern: $tok"
      fi
      return ;;
  esac

  # Anything with a path component: directory or file.
  case "$p" in
    */*)
      if [ -e "$SKEL/$p" ]; then ok "path: $tok"; return; fi
      case "$p" in
        *.*) bad "path: $tok"; return ;;
      esac
      # Extensionless module specifier (@/db/connection): try .ts / .tsx.
      if [ -e "$SKEL/$p.ts" ] || [ -e "$SKEL/$p.tsx" ]; then
        ok "path: $tok"
      else
        bad "path: $tok"
      fi
      return ;;
  esac

  # Bare filename: look for it anywhere in the skeleton (or this folder).
  if [ -e "$SKEL/$p" ] || [ -e "$p" ]; then ok "path: $tok"; return; fi
  if find "$SKEL" \( -name node_modules -o -name .next -o -name .git \) -prune -o \
       -name "$p" -print 2>/dev/null | grep -q .; then
    ok "path: $tok"
  else
    bad "path: $tok"
  fi
}

toks=$(grep -oE '`[^`]+`' "$DOC" 2>/dev/null | sed -e 's/^`//' -e 's/`$//' | sort -u)
for tok in $toks; do
  # Path-like charset only (drops SQL snippets, commands, prose fragments).
  case "$tok" in *[!A-Za-z0-9_@./-]*) continue ;; esac
  # Must contain a slash or a dot to count as a path at all.
  case "$tok" in */*|*.*) : ;; *) continue ;; esac
  check_path "$tok"
done

# ---------------------------------------------------------------------------
# 3. Dev commands: doc <-> package.json, both directions. Only commands
#    written inside backticks count, so prose can't fake a match.
# ---------------------------------------------------------------------------
script_exists() {
  node -e "const s = require('./$SKEL/package.json').scripts || {}; process.exit(s['$1'] ? 0 : 1)" 2>/dev/null
}

cmd_tokens=$(grep -oE '`[^`]*`' "$DOC" 2>/dev/null \
  | grep -E 'pnpm [a-z]' \
  | grep -oE 'pnpm [a-z][a-z:-]*' \
  | sed 's/^pnpm //' \
  | sort -u)
for c in $cmd_tokens; do
  case "$c" in
    install|add|remove|update|dlx|exec|create|why|store|prune)
      ok "command (pnpm builtin): pnpm $c" ;;
    *)
      if script_exists "$c"; then ok "command: pnpm $c"; else bad "command: pnpm $c"; fi ;;
  esac
done

for s in $(node -e "Object.keys(require('./$SKEL/package.json').scripts || {}).forEach(k => console.log(k))" 2>/dev/null); do
  if grep -qE "pnpm $s([^a-z:-]|$)" "$DOC" 2>/dev/null; then
    ok "documented: pnpm $s"
  else
    bad "documented: pnpm $s"
  fi
done

# ---------------------------------------------------------------------------
# 4. The skeleton carries its own copy of the template, byte-identical.
# ---------------------------------------------------------------------------
if [ -f "$SKEL/CLAUDE.md" ]; then
  if diff -q "$DOC" "$SKEL/CLAUDE.md" >/dev/null 2>&1; then
    ok "skeleton/CLAUDE.md is identical to the template"
  else
    bad "skeleton/CLAUDE.md is identical to the template (re-copy it)"
  fi
else
  bad "skeleton/CLAUDE.md exists"
fi

# ---------------------------------------------------------------------------
# 5. Migration hygiene: NNNN_slug.sql, contiguous from 0001.
# ---------------------------------------------------------------------------
mig_names=$(ls "$SKEL/migrations" 2>/dev/null)
badnames=$(printf '%s\n' "$mig_names" | grep -vE '^[0-9]{4}_[a-z0-9_]+\.sql$')
if [ -n "$mig_names" ] && [ -z "$badnames" ]; then
  ok "migration names all match NNNN_slug.sql"
else
  bad "migration names all match NNNN_slug.sql ($badnames)"
fi

n=$(printf '%s\n' "$mig_names" | grep -c .)
nums=$(printf '%s\n' "$mig_names" | sed -E 's/^([0-9]{4})_.*/\1/' | tr '\n' ' ')
exp=$(seq 1 "$n" 2>/dev/null | awk '{printf "%04d ", $1}')
if [ "$nums" = "$exp" ]; then
  ok "migration numbers are contiguous from 0001"
else
  bad "migration numbers are contiguous from 0001 (got:$nums want:$exp)"
fi

# ---------------------------------------------------------------------------
# 6. Runtime checks (only when the skeleton's dependencies are installed).
# ---------------------------------------------------------------------------
if [ -d "$SKEL/node_modules" ]; then
  echo "-- runtime checks (skeleton/node_modules present) --"
  if (cd "$SKEL" && node --test tests/*.test.ts >/dev/null 2>&1); then
    ok "runtime: node --test passes"
  else
    bad "runtime: node --test passes"
  fi
  if (cd "$SKEL" && ./node_modules/.bin/tsc --noEmit >/dev/null 2>&1); then
    ok "runtime: tsc --noEmit clean"
  else
    bad "runtime: tsc --noEmit clean"
  fi
  if (cd "$SKEL" && ./node_modules/.bin/eslint >/dev/null 2>&1); then
    ok "runtime: eslint clean"
  else
    bad "runtime: eslint clean"
  fi
  if (cd "$SKEL" && ./node_modules/.bin/next build --turbopack >/dev/null 2>&1); then
    ok "runtime: next build succeeds"
  else
    bad "runtime: next build succeeds"
  fi
else
  echo "-- runtime checks skipped (no skeleton/node_modules; run: cd skeleton && pnpm install) --"
fi

NUM_OK=$(grep -c '^ok' "$RESULTS")
NUM_BAD=$(grep -c '^BAD' "$RESULTS")
echo
echo "== $NUM_OK passed, $NUM_BAD failed =="
[ "$NUM_BAD" -eq 0 ]
