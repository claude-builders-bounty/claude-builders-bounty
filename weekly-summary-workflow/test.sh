#!/usr/bin/env bash
#
# test.sh — structural test suite for weekly-dev-summary.json
#
# Validates the exported n8n workflow the way n8n itself will: the file
# parses, every node is well-formed, every connection references an
# existing node, the cron trigger is a valid Friday-17:00 schedule, the
# required node types are present (trigger, GitHub API calls, Claude
# call, Discord delivery), the Config placeholders exist and are
# documented, and the README's setup is 5 steps or fewer.
#
# Usage: bash test.sh
# Exit:  0 when all checks pass, 1 otherwise.

set -u

DIR="$(cd "$(dirname "$0")" && pwd)"

python3 - "$DIR/weekly-dev-summary.json" "$DIR/README.md" <<'PY'
import json
import re
import sys

wf_path, readme_path = sys.argv[1], sys.argv[2]
N_OK = 0
N_BAD = 0


def ok(msg):
    global N_OK
    N_OK += 1
    print(f"  ok   - {msg}")


def bad(msg):
    global N_BAD
    N_BAD += 1
    print(f"  N_BAD - {msg}")


def check(cond, msg):
    if cond:
        ok(msg)
    else:
        bad(msg)


# ------------------------------------------------------- parse the workflow
try:
    with open(wf_path) as f:
        wf = json.load(f)
    ok("weekly-dev-summary.json parses as JSON (json.load)")
except Exception as e:  # noqa: BLE001
    bad(f"workflow parses: {e}")
    print(f"\n== {N_OK} passed, {N_BAD} failed ==")
    sys.exit(1)

print("== file & top level ==")
check(isinstance(wf.get("name"), str) and wf["name"].strip() != "", "workflow has a non-empty name")
check(isinstance(wf.get("nodes"), list) and len(wf["nodes"]) > 0, "nodes is a non-empty list")
check(isinstance(wf.get("connections"), dict), "connections is an object")
check(isinstance(wf.get("settings"), dict), "settings is an object")
check(isinstance(wf.get("pinData"), dict), "pinData is an object")

nodes = wf["nodes"]
by_name = {n.get("name"): n for n in nodes}
names = [n.get("name") for n in nodes]
ids = [n.get("id") for n in nodes]
types = {n.get("name"): n.get("type") for n in nodes}

print("== nodes ==")
complete = [
    n.get("name")
    for n in nodes
    if all(k in n for k in ("id", "name", "type", "typeVersion", "position", "parameters"))
    and isinstance(n.get("position"), list)
    and len(n["position"]) == 2
    and all(isinstance(c, (int, float)) for c in n["position"])
]
check(len(complete) == len(nodes), f"every node has id/name/type/typeVersion/position/parameters ({len(complete)}/{len(nodes)})")
check(len(set(names)) == len(names), "node names are unique")
check(len(set(ids)) == len(ids), "node ids are unique")

print("== connections ==")
conns = wf["connections"]
src_ok = all(src in by_name for src in conns)
check(src_ok, "every connection source references an existing node")
targets = [
    (src, c.get("node"), c.get("index"))
    for src, block in conns.items()
    for outputs in block.get("main", [])
    for c in outputs
]
tgt_ok = all(t in by_name for _, t, _ in targets)
check(tgt_ok, "every connection target references an existing node")
idx_ok = all(isinstance(i, int) and i >= 0 for _, _, i in targets)
check(idx_ok, "every connection index is a valid input index")
merge_in = sorted(i for _, t, i in targets if t == "Merge Activity")
check(merge_in == [0, 1, 2], f"the 3 GitHub branches feed Merge inputs 0/1/2 (got {merge_in})")
check(all(src != t for src, t, _ in targets), "no self-connections")

print("== trigger & cron schedule ==")
trigger_types = ("n8n-nodes-base.scheduleTrigger", "n8n-nodes-base.cron", "n8n-nodes-base.manualTrigger", "n8n-nodes-base.n8nTrigger")
triggers = [n for n in nodes if n.get("type") in trigger_types]
check(len(triggers) == 1, f"exactly one trigger node (found {len(triggers)})")
trigger = triggers[0] if triggers else {}
incoming = {t for _, t, _ in targets}
check(trigger.get("name") not in incoming, "the trigger has no incoming connections")
non_trigger_unconnected = [
    n["name"] for n in nodes
    if n.get("type") != "n8n-nodes-base.stickyNote"
    and n["name"] not in incoming
    and n["name"] != trigger.get("name")
]
check(not non_trigger_unconnected, f"no orphan nodes besides the trigger (stray: {non_trigger_unconnected})")

cron = None
rule = trigger.get("parameters", {}).get("rule", {})
for interval in rule.get("interval", []):
    if interval.get("field") == "cronExpression":
        cron = interval.get("expression", "")
check(cron is not None, "trigger uses a cron expression (scheduleTrigger → Custom (Cron))")
if cron:
    fields = cron.split()
    check(len(fields) == 5, f"cron expression has exactly 5 fields (got {len(fields)}: {cron!r})")
    valid = all(re.fullmatch(r"[0-9][0-9,/\-]*|[*]", f) for f in fields)
    check(valid, "every cron field is valid (digits, *, / , -)")
    check(fields[0] == "0" and fields[1] == "17" and fields[4] == "5",
          f"cron fires Fridays at 17:00 (minute 0, hour 17, day-of-week 5)")

print("== required node types ==")
http = [n for n in nodes if n.get("type") == "n8n-nodes-base.httpRequest"]
gh = [n for n in http if "api.github.com" in str(n["parameters"].get("url", ""))]
check(len(gh) >= 3, f"≥3 HTTP Request nodes call api.github.com (found {len(gh)})")
claude = [n for n in http if "api.anthropic.com" in str(n["parameters"].get("url", ""))]
check(len(claude) == 1, "exactly one HTTP Request node calls api.anthropic.com (the Claude call)")
if claude:
    body = str(claude[0]["parameters"].get("jsonBody", ""))
    check("CLAUDE_MODEL" in body and "messages" in body, "the Claude call sends a model + messages body")
    check(claude[0]["parameters"].get("method") == "POST", "the Claude call is a POST")
merges = [n for n in nodes if n.get("type") == "n8n-nodes-base.merge"]
check(
    any(m["parameters"].get("mode") == "append" and m["parameters"].get("numberInputs") == 3 for m in merges),
    "a Merge node aggregates the 3 branches in append mode with 3 inputs",
)
code = [n for n in nodes if n.get("type") == "n8n-nodes-base.code"]
check(
    len(code) >= 2
    and all(c["parameters"].get("mode") == "runOnceForAllItems" and c["parameters"].get("jsCode") for c in code),
    f"≥2 Code nodes (runOnceForAllItems, non-empty jsCode) (found {len(code)})",
)
discord = [
    n for n in http
    if "DISCORD_WEBHOOK_URL" in str(n["parameters"].get("url", ""))
    and n["parameters"].get("method") == "POST"
]
check(len(discord) == 1, "a Discord delivery node POSTs to the configured webhook URL")

print("== config placeholders ==")
set_nodes = [n for n in nodes if n.get("type") == "n8n-nodes-base.set"]
check(len(set_nodes) == 1, "exactly one Set node serves as the Config")
assignments = {}
if set_nodes:
    p = set_nodes[0]["parameters"]
    if isinstance(p.get("assignments"), dict):  # set v3.3+ (assignmentCollection)
        for a in p["assignments"].get("assignments", []):
            assignments[a.get("name")] = a.get("value")
    elif isinstance(p.get("fields"), dict):  # set v2 (fields.values)
        for a in p["fields"].get("values", []):
            assignments[a.get("name")] = a.get("value")
required = {"GITHUB_REPO", "GITHUB_TOKEN", "LANGUAGE", "ANTHROPIC_API_KEY", "CLAUDE_MODEL", "DISCORD_WEBHOOK_URL"}
missing = required - set(assignments)
check(not missing, f"Config defines all placeholders {sorted(required)} (missing: {sorted(missing)})")
check(assignments.get("LANGUAGE") in ("EN", "FR"), f"LANGUAGE defaults to EN or FR (got {assignments.get('LANGUAGE')!r})")
check(assignments.get("CLAUDE_MODEL") == "claude-sonnet-4-20250514", "CLAUDE_MODEL defaults to claude-sonnet-4-20250514")

print("== graph reachability ==")
adj = {}
for src, block in conns.items():
    adj[src] = [c.get("node") for outputs in block.get("main", []) for c in outputs]
seen = set()
stack = [trigger.get("name")]
while stack:
    cur = stack.pop()
    if cur in seen:
        continue
    seen.add(cur)
    stack.extend(adj.get(cur, []))
stickies = {n["name"] for n in nodes if n.get("type") == "n8n-nodes-base.stickyNote"}
unreachable = [n["name"] for n in nodes if n["name"] not in seen and n["name"] not in stickies]
check(not unreachable, f"every non-sticky node is reachable from the trigger (stray: {unreachable})")

print("== README ==")
try:
    with open(readme_path) as f:
        readme = f.read()
except Exception as e:  # noqa: BLE001
    readme = ""
    bad(f"README.md readable: {e}")
for token in ("GITHUB_REPO", "DISCORD_WEBHOOK_URL", "LANGUAGE", "CLAUDE_MODEL", "claude-sonnet-4-20250514", "Discord"):
    check(token in readme, f"README documents {token}")
m = re.search(r"^## Setup.*?(?=^## |\Z)", readme, re.S | re.M)
steps = re.findall(r"^\d+\.\s", m.group(0), re.M) if m else []
check(bool(m) and len(steps) <= 5, f"README setup section has ≤5 numbered steps (found {len(steps)})")

print()
print(f"== {N_OK} passed, {N_BAD} failed ==")
sys.exit(0 if N_BAD == 0 else 1)
PY
