#!/usr/bin/env bash
#
# test.sh — test suite for destructive-guard (hook.py + install.sh)
#
# Feeds JSON fixtures (destructive + benign commands) through the hook and
# asserts deny/allow decisions, deny-reason wording, blocked.log lines
# (timestamp / rule / cwd / command), fail-open behavior on bad input, the
# disable switch, and the installer (fresh install, idempotency, settings
# merge, corrupt-settings backup, installed hook actually denies).
#
# Usage: bash test.sh
# Exit:  0 when all checks pass, 1 otherwise.

set -u

DIR="$(cd "$(dirname "$0")" && pwd)"
HOOK="$DIR/hook.py"
INSTALLER="$DIR/install.sh"
PASS=*** FAIL=0

ok()  { PASS=*** echo "  ok   - $1"; }
bad() { FAIL=$((FAIL + 1)); echo "  FAIL - $1"; }

T="$(mktemp -d "${TMPDIR:-/tmp}/dg-test.XXXXXX")"
trap 'rm -rf "$T"' EXIT
PROJ="$T/project"
LOG="$T/blocked.log"
mkdir -p "$PROJ"

# --------------------------------------------------------------- helpers ---

# payload CMD [CWD] [TOOL] → PreToolUse JSON on stdout
payload() {
  python3 -c 'import json,sys
print(json.dumps({"hook_event_name":"PreToolUse","tool_name":sys.argv[3],
                  "tool_input":{"command":sys.argv[1]},"cwd":sys.argv[2]}))' \
    "$1" "${2:-$PROJ}" "${3:-Bash}"
}

# run_hook CMD → sets OUT (hook stdout) and RC (hook exit code)
run_hook() {
  OUT="$(payload "$1" | DESTRUCTIVE_GUARD_LOG="$LOG" python3 "$HOOK")"
  RC=$?
}

# expect_deny LABEL CMD — exit 0, deny decision, non-empty reason
expect_deny() {
  run_hook "$2"
  if [ "$RC" -eq 0 ] \
     && printf '%s' "$OUT" | grep -q '"permissionDecision": "deny"' \
     && printf '%s' "$OUT" | grep -q '"permissionDecisionReason": "destructive-guard blocked'; then
    ok "$1"
  else
    bad "$1 (rc=$RC out=${OUT:-<empty>})"
  fi
}

# expect_allow LABEL CMD — exit 0 and SILENCE (no decision = no interference)
expect_allow() {
  run_hook "$2"
  if [ "$RC" -eq 0 ] && [ -z "$OUT" ]; then
    ok "$1"
  else
    bad "$1 (rc=$RC out=${OUT:-<empty>})"
  fi
}

# field_of LINE INDEX — one tab-separated field of a log line
field_of() {
  printf '%s\n' "$1" | python3 -c 'import sys; print(sys.stdin.readline().split("\t")['"$2"'])'
}

# ---------------------------------------------------------- deny rules ---

echo "== rm -rf (any spelling) =="
expect_deny "rm -rf build"              "rm -rf build"
expect_deny "rm -fr (swapped flags)"    "rm -fr dist"
expect_deny "rm -r -f (separate)"       "rm -r -f dist"
expect_deny "rm --recursive --force"    "rm --recursive --force dist"
expect_deny "sudo rm -rf"               "sudo rm -rf /var/log/app"
expect_deny "/bin/rm -rf"               "/bin/rm -rf tmp"
expect_deny "rm -rf inside find -exec"  'find . -name "*.tmp" -exec rm -rf {} \;'

echo "== DROP TABLE =="
expect_deny "DROP TABLE users"          "DROP TABLE users"
expect_deny "drop table (lowercase)"    "drop table staging"
expect_deny "DROP TABLE IF EXISTS"      "psql app -c 'DROP TABLE IF EXISTS staging'"

echo "== TRUNCATE =="
expect_deny "TRUNCATE TABLE events"     "TRUNCATE TABLE events"
expect_deny "truncate (bare table)"     "truncate sessions"
expect_deny "TRUNCATE inside psql -c"   'psql app -c "TRUNCATE TABLE events"'

echo "== git push --force =="
expect_deny "git push --force"          "git push --force"
expect_deny "git push -f"               "git push -f origin main"
expect_deny "git push +refspec"         "git push origin +main"
expect_deny "git push --force in &&"    "git add -A && git commit -m x && git push --force"

echo "== DELETE FROM without WHERE =="
expect_deny "DELETE FROM sessions"      "DELETE FROM sessions"
expect_deny "delete from; trailing ;"   "delete from cache;"
expect_deny "DELETE inside mysql -e"    'mysql app -e "DELETE FROM cache"'
expect_deny "WHERE on the OTHER stmt"   "DELETE FROM a; DELETE FROM b WHERE x=1"

echo "== multiple rules in one command =="
expect_deny "rm -rf && DROP TABLE"      "rm -rf dist && DROP TABLE t"

# --------------------------------------------------------- allow rules ---

echo "== benign commands pass through silently =="
expect_allow "ls -la"                   "ls -la"
expect_allow "npm test"                 "npm test"
expect_allow "rm single file"           "rm notes.txt"
expect_allow "rm -r (no force)"         "rm -r dist"
expect_allow "rm -f (no recursive)"     "rm -f notes.txt"
expect_allow "grep -r"                  "grep -r pattern src"
expect_allow "git push"                 "git push"
expect_allow "git push origin main"     "git push origin main"
expect_allow "git status"               "git status"
expect_allow "chmod -R"                 "chmod -R 755 dist"
expect_allow "DELETE ... WHERE"         "DELETE FROM sessions WHERE id = 5"
expect_allow "both DELETEs have WHERE"  "DELETE FROM a WHERE x=1; DELETE FROM b WHERE y=2"
expect_allow "truncate -s (coreutils)"  "truncate -s 100 big.log"
expect_allow "empty command"            ""

echo "== push --force-with-lease is allowed (documented choice) =="
expect_allow "git push --force-with-lease"       "git push --force-with-lease"
expect_allow "git push --force-with-lease=X"     "git push --force-with-lease=origin/main"
expect_deny  "...but --force alongside it still denies" "git push --force-with-lease --force"

echo "== escape hatch & multi-line SQL =="
expect_deny  "DELETE FROM a && DELETE FROM b"    "DELETE FROM a && DELETE FROM b"
expect_allow "WHERE on the next line is fine"    $'DELETE FROM sessions\nWHERE id = 5'
expect_allow "# dg-ok marker passes the guard"   "rm -rf dist # dg-ok"
expect_allow "#dg-ok (no space) passes too"      "DROP TABLE t #dg-ok"

# ------------------------------------------------------------ protocol ---

echo "== protocol: non-Bash tool, bad input, disable switch =="

OUT="$(payload "rm -rf x" "$PROJ" "Read" | DESTRUCTIVE_GUARD_LOG="$LOG" python3 "$HOOK")"; RC=$?
if [ "$RC" -eq 0 ] && [ -z "$OUT" ]; then ok "tool_name=Read → silent"; else bad "tool_name=Read (rc=$RC out=$OUT)"; fi

OUT="$(printf 'not json{{{' | DESTRUCTIVE_GUARD_LOG="$LOG" python3 "$HOOK")"; RC=$?
if [ "$RC" -eq 0 ] && [ -z "$OUT" ]; then ok "malformed JSON → fail open"; else bad "malformed JSON (rc=$RC out=$OUT)"; fi

OUT="$(printf '' | DESTRUCTIVE_GUARD_LOG="$LOG" python3 "$HOOK")"; RC=$?
if [ "$RC" -eq 0 ] && [ -z "$OUT" ]; then ok "empty stdin → silent"; else bad "empty stdin (rc=$RC out=$OUT)"; fi

OUT="$(printf '{"tool_name":"Bash","tool_input":{}}' | DESTRUCTIVE_GUARD_LOG="$LOG" python3 "$HOOK")"; RC=$?
if [ "$RC" -eq 0 ] && [ -z "$OUT" ]; then ok "tool_input without command → silent"; else bad "missing command (rc=$RC out=$OUT)"; fi

OUT="$(payload "rm -rf x" | DESTRUCTIVE_GUARD_LOG="$LOG" DESTRUCTIVE_GUARD_DISABLE=1 python3 "$HOOK")"; RC=$?
if [ "$RC" -eq 0 ] && [ -z "$OUT" ]; then ok "DESTRUCTIVE_GUARD_DISABLE=1 → bypass"; else bad "disable switch (rc=$RC out=$OUT)"; fi

# ----------------------------------------------------------- blocked.log ---

echo "== blocked.log =="
LOG2="$T/log2/blocked.log" # nested dir that does not exist yet
run_logged() { # run_logged CMD → hook with LOG2
  OUT="$(payload "$1" | DESTRUCTIVE_GUARD_LOG="$LOG2" python3 "$HOOK")"
  RC=$?
}

run_logged "rm -rf dist"
run_logged "DROP TABLE t"
run_logged "ls -la" # must NOT log

LINES="$(wc -l < "$LOG2" | tr -d ' ')"
if [ "$LINES" = "2" ]; then
  ok "2 denies logged, allow not logged (nested log dir auto-created)"
else
  bad "expected 2 log lines, got $LINES"
fi

L1="$(sed -n 1p "$LOG2")"
L2="$(sed -n 2p "$LOG2")"

NFIELD="$(printf '%s\n' "$L1" | awk -F'\t' '{print NF}')"
if [ "$NFIELD" = "5" ]; then ok "log line has 5 tab-separated fields"; else bad "field count=$NFIELD"; fi

F0="$(field_of "$L1" 0)"
if printf '%s' "$F0" | grep -qE '^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}[+-][0-9]{2}:[0-9]{2}$'; then
  ok "field 0 is an ISO-8601 timestamp ($F0)"
else
  bad "timestamp field wrong: $F0"
fi

F1="$(field_of "$L1" 1)"
if [ "$F1" = "BLOCKED" ]; then ok "field 1 is BLOCKED"; else bad "field 1 = $F1"; fi

F2="$(field_of "$L1" 2)"
if [ "$F2" = "rm-rf" ]; then ok "field 2 names the rule (rm-rf)"; else bad "field 2 = $F2"; fi

F3="$(field_of "$L1" 3)"
if [ "$F3" = "$PROJ" ]; then ok "field 3 is the project path (cwd)"; else bad "field 3 = $F3"; fi

F4="$(field_of "$L1" 4)"
if [ "$(printf '%s' "$F4" | python3 -c 'import json,sys; print(json.load(sys.stdin))')" = "rm -rf dist" ]; then
  ok "field 4 is the JSON-encoded command"
else
  bad "field 4 = $F4"
fi

F2b="$(field_of "$L2" 2)"
if [ "$F2b" = "drop-table" ]; then ok "second line names drop-table"; else bad "line 2 rule = $F2b"; fi

run_logged "rm -rf a && DROP TABLE b"
F2c="$(sed -n 3p "$LOG2" | awk -F'\t' '{print $3}')"
if [ "$F2c" = "rm-rf+drop-table" ]; then
  ok "multi-rule block logs rm-rf+drop-table"
else
  bad "multi-rule field = $F2c"
fi

BEFORE="$(wc -l < "$LOG2" | tr -d ' ')"
run_logged "rm -rf dist # dg-ok" # marker: allowed AND unlogged
AFTER="$(wc -l < "$LOG2" | tr -d ' ')"
if [ "$BEFORE" = "$AFTER" ]; then
  ok "# dg-ok marker is neither denied nor logged"
else
  bad "marker run changed log lines ($BEFORE → $AFTER)"
fi

PROJ2="$T/other-project"
mkdir -p "$PROJ2"
OUT="$(payload "truncate x" "$PROJ2" | DESTRUCTIVE_GUARD_LOG="$LOG2" python3 "$HOOK")"
F3b="$(sed -n 4p "$LOG2" | awk -F'\t' '{print $4}')"
if [ "$F3b" = "$PROJ2" ]; then ok "cwd recorded per-run ($PROJ2)"; else bad "cwd field = $F3b"; fi

# ------------------------------------------------------------- install ---

echo "== install.sh =="
H1="$T/home1"
mkdir -p "$H1"
IOUT="$(HOME="$H1" bash "$INSTALLER" 2>&1)"; IRC=$?
if [ "$IRC" -eq 0 ]; then ok "install exits 0"; else bad "install rc=$IRC: $IOUT"; fi
if printf '%s' "$IOUT" | grep -q "ok  - smoke test"; then
  ok "installer smoke test passes"
else
  bad "installer smoke test: $IOUT"
fi
if [ -x "$H1/.claude/hooks/destructive-guard.py" ]; then
  ok "hook installed and executable"
else
  bad "hook missing/not executable"
fi

CNT="$(grep -c 'destructive-guard\.py' "$H1/.claude/settings.json" 2>/dev/null || true)"
if [ "$CNT" = "1" ]; then ok "settings.json registers exactly one entry"; else bad "settings entries=$CNT"; fi

HOME="$H1" bash "$INSTALLER" >/dev/null 2>&1
CNT="$(grep -c 'destructive-guard\.py' "$H1/.claude/settings.json")"
if [ "$CNT" = "1" ]; then ok "re-install is idempotent"; else bad "after re-install entries=$CNT"; fi

SOUT="$(printf '{"tool_name":"Bash","tool_input":{"command":"rm -rf x"},"cwd":"%s"}' "$PROJ" \
  | DESTRUCTIVE_GUARD_LOG="$T/inst.log" "$H1/.claude/hooks/destructive-guard.py")"
if printf '%s' "$SOUT" | grep -q '"permissionDecision": "deny"'; then
  ok "installed hook denies rm -rf"
else
  bad "installed hook: $SOUT"
fi

# settings merge: pre-existing keys and hooks survive
H2="$T/home2"
mkdir -p "$H2/.claude"
printf '%s\n' '{"theme":"dark","hooks":{"PostToolUse":[{"matcher":"Write","hooks":[{"type":"command","command":"echo hi"}]}]}}' \
  > "$H2/.claude/settings.json"
HOME="$H2" bash "$INSTALLER" >/dev/null 2>&1
if python3 - "$H2/.claude/settings.json" <<'PYEOF'
import json, sys
d = json.load(open(sys.argv[1]))
assert d.get("theme") == "dark", "theme lost"
post = d.get("hooks", {}).get("PostToolUse", [])
assert post and post[0]["matcher"] == "Write", "PostToolUse lost"
pre = d.get("hooks", {}).get("PreToolUse", [])
assert any(g.get("matcher") == "Bash" for g in pre), "PreToolUse not added"
PYEOF
then
  ok "install merges: theme + PostToolUse kept, PreToolUse added"
else
  bad "settings merge wrong"
fi

# corrupt settings.json → backed up, fresh valid file written
H3="$T/home3"
mkdir -p "$H3/.claude"
printf '%s' '{oops not json' > "$H3/.claude/settings.json"
HOME="$H3" bash "$INSTALLER" >/dev/null 2>&1
if [ -f "$H3/.claude/settings.json.bak" ] \
   && python3 -c 'import json,sys; json.load(open(sys.argv[1]))' "$H3/.claude/settings.json" 2>/dev/null; then
  ok "corrupt settings.json backed up to .bak, valid file written"
else
  bad "corrupt settings handling"
fi

# ---------------------------------------------------------------- report ---

echo ""
echo "== $PASS passed, $FAIL failed =="
[ "$FAIL" -eq 0 ]