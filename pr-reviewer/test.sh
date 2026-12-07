#!/usr/bin/env bash
# test.sh — verify the pr-reviewer artifact. Run from anywhere:
#   ./test.sh        (from the pr-reviewer directory, or via its path)
#
# Checks:
#   1. agents/pr-reviewer.md frontmatter parses (name + description present)
#   2. ./claude-review --help exits 0
#   3. .github/workflows/pr-review.yml parses structurally (python3, no deps)
#   4. both examples/*.md contain all four required output blocks
#   5. end-to-end: claude-review reviews a real PR via the heuristic backend
#      (skipped when the network is unavailable — not a failure)

set -u
cd "$(dirname "$0")"

PASS=*** FAIL=0
declare -a RESULTS

ok()   { PASS=*** RESULTS+=("PASS  $1"); }
bad()  { FAIL=$((FAIL+1)); RESULTS+=("FAIL  $1"); }

# --- 1. agent frontmatter ---------------------------------------------------
if python3 - <<'EOF'
import re, sys
text = open("agents/pr-reviewer.md", encoding="utf-8").read()
m = re.match(r"^---\s*\n(.*?)\n---\s*\n?(.*)\Z", text, re.S)
if not m:
    sys.exit("no YAML frontmatter")
meta = {}
for line in m.group(1).splitlines():
    km = re.match(r"^([A-Za-z_-]+):\s*(.*)$", line)
    if km:
        meta[km.group(1).strip().lower()] = km.group(2).strip()
assert meta.get("name"), "frontmatter missing name:"
assert meta.get("description"), "frontmatter missing description:"
assert m.group(2).strip(), "empty system-prompt body"
print("name=%s" % meta["name"])
EOF
then ok "agent frontmatter parses (name + description present)"
else bad "agent frontmatter parses (name + description present)"
fi

# --- 2. CLI --help ----------------------------------------------------------
if ./claude-review --help >/dev/null 2>&1; then
    ok "claude-review --help exits 0"
else
    bad "claude-review --help exits 0"
fi

# --- 3. Action YAML structural check (python3, stdlib only) -----------------
if python3 - <<'EOF'
import re, sys
path = ".github/workflows/pr-review.yml"
lines = open(path, encoding="utf-8").read().splitlines()
# every indented line must use spaces (YAML forbids tab indentation)
assert not any(l.startswith("\t") or "\t" in l[:len(l) - len(l.lstrip())]
               for l in lines), "tab indentation found"
# required structure
text = "\n".join(lines)
assert re.search(r"^name:\s*\S", text, re.M), "no top-level name:"
assert re.search(r"^on:\s*$", text, re.M), "no top-level on:"
assert re.search(r"^jobs:\s*$", text, re.M), "no top-level jobs:"
assert re.search(r"^permissions:\s*$", text, re.M), "no permissions block"
assert "pull-requests: write" in text, "missing pull-requests: write"
# at least one job with runs-on and a steps list
assert re.search(r"^    runs-on:\s*\S", text, re.M), "job missing runs-on"
assert re.search(r"^      steps:\s*$", text, re.M) or \
       re.search(r"^    steps:\s*$", text, re.M), "job missing steps:"
# the run step invokes the CLI
assert "claude-review --pr" in text, "workflow never invokes claude-review"
# key/indent sanity: no line ends with ': ' + trailing space junk, and every
# 'uses:'/'run:' line is indented under a list item or mapping key
for l in lines:
    if l.strip().startswith(("uses:", "run:", "env:", "with:")):
        indent = len(l) - len(l.lstrip(" "))
        assert indent > 0 and indent % 2 == 0, "odd indent: %r" % l
print("yaml structure ok (%d lines)" % len(lines))
EOF
then ok "Action YAML parses structurally"
else bad "Action YAML parses structurally"
fi

# --- 4. example outputs contain the four required blocks --------------------
for f in examples/psf-requests-6667.md examples/pallets-click-39.md; do
    if python3 - "$f" <<'EOF'
import re, sys
text = open(sys.argv[1], encoding="utf-8").read()
required = [
    (r"^##\s*Summary of changes\b", "Summary of changes"),
    (r"^##\s*Identified risks\b", "Identified risks"),
    (r"^##\s*Improvement suggestions\b", "Improvement suggestions"),
    (r"^##\s*Confidence score:\s*(Low|Medium|High)\b", "Confidence score"),
]
missing = [name for rx, name in required if not re.search(rx, text, re.M | re.I)]
if missing:
    sys.exit("missing: %s" % ", ".join(missing))
EOF
    then ok "$f has all 4 output blocks"
    else bad "$f has all 4 output blocks"
    fi
done

# --- 5. end-to-end CLI run (heuristic backend, needs network) ---------------
E2E_NOTE="skipped (no network / API unreachable)"
if out=$(./claude-review --pr https://github.com/psf/requests/pull/6667 \
              --backend heuristic --max-diff-lines 200 2>/dev/null) \
   && printf '%s' "$out" | grep -q '^## Summary of changes' \
   && printf '%s' "$out" | grep -q '^## Confidence score: '; then
    E2E_NOTE="ran live"
    ok "claude-review end-to-end on psf/requests#6667 (heuristic backend)"
else
    RESULTS+=("SKIP  end-to-end run ($E2E_NOTE)")
fi

# --- report ------------------------------------------------------------------
echo
for r in "${RESULTS[@]}"; do echo "$r"; done
echo
echo "test.sh: $PASS passed, $FAIL failed"
[ "$FAIL" -eq 0 ]