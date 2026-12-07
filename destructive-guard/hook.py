#!/usr/bin/env python3
"""
destructive-guard — a Claude Code PreToolUse hook that blocks destructive
bash commands before they run.

Protocol (verified against code.claude.com/docs/en/hooks):
  stdin  one JSON object:  {"hook_event_name": "PreToolUse",
         "tool_name": "Bash", "tool_input": {"command": "..."},
         "cwd": "/path/to/project", ...}
  stdout on a block: {"hookSpecificOutput": {"hookEventName": "PreToolUse",
         "permissionDecision": "deny", "permissionDecisionReason": "..."}}
  stdout on allow:   NOTHING (exit 0 with no output = no decision, so the
         normal permission flow applies untouched — the guard never
         pre-approves anything)

Blocked patterns (see README for the rationale behind each):
  rm -rf ...                    recursive + force removal, any spelling
  DROP TABLE ...                any case, IF EXISTS included
  TRUNCATE [TABLE] x            but not coreutils `truncate -s N file`
  git push --force / -f / +ref  --force-with-lease is allowed on purpose
  DELETE FROM x                 without WHERE in the same statement

Every block appends one TSV line to the log (default
~/.claude/hooks/blocked.log, override with DESTRUCTIVE_GUARD_LOG):

  <ISO-8601 timestamp>\tBLOCKED\t<rule(s)>\t<cwd>\t<json-encoded command>

Escape hatch: the hook is stateless, so a user-confirmed destructive
command would be denied forever. Append the bash comment `# dg-ok` to
re-run it past the guard (`rm -rf dist # dg-ok`) — the deny reason tells
Claude about it. Marked commands are neither denied nor logged.

Environment:
  DESTRUCTIVE_GUARD_LOG=path     alternate log file
  DESTRUCTIVE_GUARD_DISABLE=1    bypass the guard entirely (1/true/yes)

The hook fails open: an internal error prints a warning to stderr and lets
the tool call through, so a guard bug can never wedge a session.

Python 3.8+, standard library only.

Exercise it by hand:
  echo '{"tool_name":"Bash","tool_input":{"command":"rm -rf /tmp/x"},' \
       '"cwd":"'$PWD'"}' | python3 hook.py
"""

import json
import os
import re
import shlex
import sys
from datetime import datetime

# --------------------------------------------------------------------------
# rules
# --------------------------------------------------------------------------
#
# Tokens that end a "statement" for flag-scanning purposes: flags of one
# command must never attach to another (rm foo && grep -rf . stays allowed).

SEP_TOKENS = {"&&", "||", "|", ";", "&", "(", ")"}


def _tokenize(stmt):
    """shlex-split a statement; fall back to whitespace split on bad quotes."""
    try:
        return shlex.split(stmt)
    except ValueError:
        return stmt.split()


def _stmts(cmd):
    """Split a command at shell separators so rules see one command at a time."""
    return [s for s in re.split(r"&&|\|\||[;|&()\n]", cmd) if s.strip()]


def _rm_flags(tokens, start):
    """(recursive?, force?) for the flag run following an `rm` token.

    Short-flag clusters are checked per character (`-rf`, `-fr`, `-rF`),
    long flags by name (`--recursive`, `--force`). Scanning continues past
    operands because rm accepts flags after them (`rm x -rf`).
    """
    rec = force = False
    for t in tokens[start:]:
        if t in SEP_TOKENS:
            break
        if not t.startswith("-") or t == "-":
            continue
        if t == "--recursive":
            rec = True
        elif t == "--force":
            force = True
        elif not t.startswith("--"):
            body = t[1:]
            if "r" in body or "R" in body:
                rec = True
            if "f" in body:
                force = True
    return rec, force


def hit_rm_rf(cmd):
    for stmt in _stmts(cmd):
        tokens = _tokenize(stmt)
        for i, t in enumerate(tokens):
            if t != "rm" and not t.endswith("/rm"):
                continue
            if _rm_flags(tokens, i + 1) == (True, True):
                return True
    return False


def hit_drop_table(cmd):
    return re.search(r"\bdrop\s+table\b", cmd, re.IGNORECASE) is not None


def hit_truncate(cmd):
    # SQL `TRUNCATE [TABLE] name` — but not coreutils `truncate -s N file`,
    # which resizes instead of wiping.
    return re.search(
        r"\btruncate\s+(?:table\s+)?[\"'`]?[A-Za-z_]", cmd, re.IGNORECASE
    ) is not None


def hit_delete_no_where(cmd):
    # Per statement: `DELETE FROM a; DELETE FROM b WHERE x` blocks only the
    # first, and `DELETE FROM a && DELETE FROM b` blocks only the second.
    # Newlines do NOT split: multi-line SQL keeps its WHERE on the next line.
    # A WHERE anywhere in the same statement satisfies the rule.
    for stmt in re.split(r"\s*(?:;|&&|\|\|)\s*", cmd):
        if re.search(r"\bdelete\s+from\b", stmt, re.IGNORECASE) and not re.search(
            r"\bwhere\b", stmt, re.IGNORECASE
        ):
            return True
    return False


def hit_push_force(cmd):
    for stmt in _stmts(cmd):
        tokens = _tokenize(stmt)
        if not any(t == "git" or t.endswith("/git") for t in tokens):
            continue
        for i, t in enumerate(tokens):
            if t != "push":
                continue
            for t2 in tokens[i + 1:]:
                if t2 in SEP_TOKENS:
                    break
                if t2 == "--force":
                    return True
                if t2.startswith("--force-with-lease"):
                    continue  # the safe variant — allowed on purpose
                if t2.startswith("-") and not t2.startswith("--") and "f" in t2[1:]:
                    return True  # -f, -fv, ...
                if t2.startswith("+"):
                    return True  # +refspec force-pushes
    return False


RULES = [
    ("rm-rf", hit_rm_rf),
    ("drop-table", hit_drop_table),
    ("truncate", hit_truncate),
    ("delete-no-where", hit_delete_no_where),
    ("push-force", hit_push_force),
]

REASONS = {
    "rm-rf": (
        "rm -rf removes a whole tree recursively and without confirmation — "
        "a typo in the path is unrecoverable.\n"
        "    Safer: confirm the path with the user first, or use `rm -r` / "
        "`rm -i` when you want prompts."
    ),
    "drop-table": (
        "DROP TABLE removes the table and every row in it.\n"
        "    Safer: confirm with the user, or DELETE FROM ... WHERE to remove "
        "rows selectively."
    ),
    "truncate": (
        "TRUNCATE empties the table in one shot.\n"
        "    Safer: confirm with the user, or DELETE FROM ... WHERE for a "
        "partial clear."
    ),
    "delete-no-where": (
        "DELETE FROM without a WHERE clause empties the entire table.\n"
        "    Safer: add a WHERE clause, or confirm the full wipe with the "
        "user."
    ),
    "push-force": (
        "git push --force overwrites remote history and can clobber commits "
        "nobody has fetched.\n"
        "    Safer: git push --force-with-lease — this hook allows it; it "
        "fails when the remote branch has moved."
    ),
}

# --------------------------------------------------------------------------
# plumbing
# --------------------------------------------------------------------------


def log_path():
    p = os.environ.get("DESTRUCTIVE_GUARD_LOG")
    if p:
        return os.path.expanduser(p)
    return os.path.expanduser("~/.claude/hooks/blocked.log")


def log_block(cwd, cmd, rules):
    """Append one TSV line: timestamp, BLOCKED, rules, cwd, JSON command.

    Never raises — a broken log must not break the hook.
    """
    try:
        path = log_path()
        parent = os.path.dirname(path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        ts = datetime.now().astimezone().isoformat(timespec="seconds")
        fields = [ts, "BLOCKED", rules, cwd, json.dumps(cmd, ensure_ascii=False)]
        with open(path, "a", encoding="utf-8") as fh:
            fh.write("\t".join(fields) + "\n")
    except OSError:
        pass


def decide(cmd):
    """All rules the command trips, as [(rule, reason), ...]."""
    return [(name, REASONS[name]) for name, fn in RULES if fn(cmd)]


# Escape hatch: the hook is stateless, so a user-confirmed destructive
# command would otherwise be denied forever. A bash comment carrying
# `dg-ok` lets it through once the user has said yes.
MARKER = re.compile(r"#\s*dg-ok\b")


def main():
    if os.environ.get("DESTRUCTIVE_GUARD_DISABLE", "").lower() in ("1", "true", "yes"):
        return 0

    raw = sys.stdin.read()
    try:
        data = json.loads(raw) if raw.strip() else {}
    except ValueError:
        data = {}

    # The hook is registered with matcher "Bash"; be forgiving when it is
    # exercised by hand with a minimal payload (no tool_name).
    if data.get("tool_name", "Bash") != "Bash":
        return 0

    tool_input = data.get("tool_input")
    if not isinstance(tool_input, dict):
        return 0
    cmd = tool_input.get("command")
    if not isinstance(cmd, str) or not cmd.strip():
        return 0

    cwd = data.get("cwd")
    if not isinstance(cwd, str) or not cwd:
        cwd = os.getcwd()

    if MARKER.search(cmd):
        return 0  # user-confirmed escape hatch — neither denied nor logged

    hits = decide(cmd)
    if not hits:
        return 0  # silence = no decision = the normal permission flow applies

    log_block(cwd, cmd, "+".join(name for name, _ in hits))

    reason = "destructive-guard blocked this command:\n" + "\n".join(
        "  • " + r for _, r in hits
    )
    reason += (
        "\nIf the user confirms this is intended, re-run the command with "
        "`# dg-ok` appended (e.g. `rm -rf dist # dg-ok`)."
    )
    print(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "deny",
                    "permissionDecisionReason": reason,
                }
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:  # fail open: a guard bug must not wedge the session
        print(
            "destructive-guard: internal error, letting the call through: %s" % exc,
            file=sys.stderr,
        )
        sys.exit(0)