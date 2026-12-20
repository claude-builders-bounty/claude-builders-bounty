"""Claude Code PreToolUse guard for common destructive Bash commands."""
import datetime
import json
import os
from pathlib import Path
import re
import shlex
import sys
import tempfile

ROOT = Path.home() / ".claude"
HOOK = ROOT / "hooks" / "bash_guard.py"
ENTRY = {"type": "command", "command": 'python3 "$HOME/.claude/hooks/bash_guard.py"'}


def install():
    settings = ROOT / "settings.json"
    data = json.loads(settings.read_text(encoding="utf8")) if settings.exists() else {}
    rules = data.setdefault("hooks", {}).setdefault("PreToolUse", [])
    rule = {"matcher": "Bash", "hooks": [ENTRY]}
    if rule not in rules:
        rules.append(rule)
    HOOK.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    source = Path(__file__).read_bytes()
    if HOOK.exists() and HOOK.read_bytes() != source:
        raise SystemExit(f"Refusing to overwrite {HOOK}")
    if not HOOK.exists():
        with HOOK.open("xb") as out:
            out.write(source)
    with tempfile.NamedTemporaryFile(dir=ROOT, delete=False, mode="w", encoding="utf8") as tmp:
        json.dump(data, tmp, indent=2)
        tmp.write("\n")
    os.replace(tmp.name, settings)


def sql_reason(text):
    # Hide quoted values and comments before looking for a WHERE clause.
    clean = re.sub(r"'(?:''|[^'])*'|--[^\n]*|/\*.*?\*/", " ", text, flags=re.S)
    for statement in clean.upper().split(";"):
        if re.search(r"\bDROP\s+TABLE\b", statement):
            return "DROP TABLE removes a table"
        if re.search(r"\bTRUNCATE(?:\s+\S|$)", statement):
            return "TRUNCATE clears a table"
        delete = re.search(r"\bDELETE\s+FROM\b", statement)
        if delete and not re.search(r"\bWHERE\b", statement[delete.end():]):
            return "DELETE FROM needs a WHERE clause"


def inspect_words(words):
    while words and (words[0] in ("sudo", "env", "command", "exec") or
                     re.match(r"^\w+=", words[0])):
        words = words[1:]
    if not words:
        return
    tool = os.path.basename(words[0])
    args = words[1:]
    if tool == "TRUNCATE":
        return "TRUNCATE clears a table"
    if tool == "rm":
        flags = set()
        for arg in args:
            if arg == "--":
                break
            if arg.startswith("-") and not arg.startswith("--"):
                flags.update(arg[1:])
            if arg in ("--recursive", "--force"):
                flags.add(arg[2])
        if "f" in flags and flags.intersection("rR"):
            return "recursive forced removal"
    if tool == "git" and "push" in args:
        for arg in args[args.index("push") + 1:]:
            if arg == "--force" or re.fullmatch(r"-[a-zA-Z]*f[a-zA-Z]*", arg):
                return "force push can overwrite remote history"
    if tool in ("bash", "sh", "zsh") and "-c" in args:
        idx = args.index("-c") + 1
        if idx < len(args):
            return reason(args[idx])
    if tool not in ("echo", "printf", "grep", "rg", "cat", "git", "truncate"):
        return sql_reason(" ".join(words))


def reason(command):
    lexer = shlex.shlex(command, posix=True, punctuation_chars=";&|()\n")
    lexer.whitespace_split = True
    lexer.whitespace = " \t\r"
    lexer.commenters = ""
    words = []
    try:
        for token in lexer:
            if token and all(c in ";&|()\n" for c in token):
                why = inspect_words(words)
                if why:
                    return why
                words = []
            else:
                words.append(token)
    except ValueError:
        return "cannot parse Bash quoting safely"
    return inspect_words(words)


def main():
    event = json.load(sys.stdin)
    if event.get("tool_name") != "Bash":
        return 0
    command = event["tool_input"]["command"]
    why = reason(command)
    if not why:
        return 0
    print("Blocked Bash command: " + why, file=sys.stderr)
    record = {"timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
              "command": command, "project": event.get("cwd") or os.getcwd()}
    try:
        HOOK.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        flags = os.O_WRONLY | os.O_APPEND | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0)
        with os.fdopen(os.open(HOOK.with_name("blocked.log"), flags, 0o600), "a") as log:
            log.write(json.dumps(record) + "\n")
    except OSError as exc:
        print(f"Could not write audit log: {exc}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    if sys.argv[1:] == ["--install"]:
        install()
    else:
        sys.exit(main())
