#!/usr/bin/env python3
"""Claude Code PreToolUse hook that blocks destructive Bash commands.

Contract (Claude Code hooks):
  * the hook receives a JSON payload on stdin (tool_name, tool_input, cwd)
  * exit 0  -> allow the tool call
  * exit 2  -> block; the stderr message is shown to Claude as the reason

Design: the command is tokenized, wrapper prefixes and `sh -c` / `eval`
payloads are unwrapped, and every shell segment is inspected by argument
shape instead of by substring. That keeps `echo 'DROP TABLE users'`,
`git commit -m "docs: never git push --force"` and `mv /tmp/a /tmp/b`
allowed, while `sudo -u root /bin/rm -rf /`, `bash -c 'rm -rf /'`,
`git -C . push --force` and `git push origin +main` are blocked.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import sys
from datetime import datetime, timezone
from pathlib import Path

EXIT_BLOCK = 2
DEFAULT_LOG = "~/.claude/hooks/blocked.log"

SHELLS = {"bash", "sh", "zsh", "dash", "ksh", "ash", "fish"}
INTERPRETERS = {"python", "python3", "perl", "ruby", "node"}
WRAPPERS = {
    "sudo", "doas", "env", "command", "exec", "nohup", "nice", "ionice",
    "timeout", "time", "stdbuf", "setsid", "chroot", "unbuffer", "flock",
}
# wrapper flags that consume the following token
ARG_FLAGS = {
    "sudo": {"-u", "--user", "-g", "--group", "-h", "--host", "-p", "--prompt",
             "-C", "--close-from", "-r", "--role", "-t", "--type", "-U",
             "--other-user", "-T", "--command-timeout"},
    "doas": {"-u", "-C"},
    "env": {"-u", "--unset", "-C", "--chdir", "-S", "--split-string"},
    "nice": {"-n", "--adjustment"},
    "ionice": {"-c", "-n", "-p"},
    "timeout": {"-s", "--signal", "-k", "--kill-after"},
}
SQL_CLIENTS = {
    "psql", "mysql", "mariadb", "sqlite3", "sqlite", "duckdb", "snowsql",
    "bq", "clickhouse-client", "mongosh", "mongo", "redis-cli",
}
SQL_KEYWORDS = {"delete", "drop", "truncate", "alter"}
REMOTE_FETCHERS = {"curl", "wget", "fetch", "aria2c", "http"}
SYSTEM_DIRS = {
    "/bin", "/boot", "/dev", "/etc", "/home", "/lib", "/lib64", "/opt",
    "/proc", "/root", "/sbin", "/srv", "/sys", "/usr", "/var", "/mnt", "/media",
}
SYSTEM_PREFIXES = ("/etc", "/bin", "/sbin", "/boot", "/dev", "/lib", "/proc", "/sys", "/usr")


def read_payload():
    raw = sys.stdin.read()
    if not raw.strip():
        return {}
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return {}
    return payload if isinstance(payload, dict) else {}


def extract_command(payload):
    tool = payload.get("tool_name") or payload.get("tool") or ""
    if tool and str(tool).lower() not in ("bash",):
        return None
    tool_input = payload.get("tool_input")
    if not isinstance(tool_input, dict):
        return None
    command = tool_input.get("command")
    return command if isinstance(command, str) else None


# --------------------------------------------------------------------------- #
# shell-ish parsing
# --------------------------------------------------------------------------- #

def _basename(token):
    return Path(token.replace("\\", "/")).name.lower() if token else ""


def _words(text):
    try:
        return shlex.split(text)
    except ValueError:
        return text.split()


def split_segments(command):
    """Split on ; && || | and newlines, ignoring separators inside quotes.

    Returns [(text, separator_before)] where separator_before is "pipe" for a
    segment directly after `|`, "seq" for `;`/`&&`/`||`/newline, else None.
    """
    parts, buf, quote, i, before = [], [], None, 0, None
    while i < len(command):
        char = command[i]
        if quote:
            buf.append(char)
            if char == quote and (i == 0 or command[i - 1] != "\\"):
                quote = None
            i += 1
            continue
        if char in "'\"":
            quote = char
            buf.append(char)
            i += 1
            continue
        if command.startswith("&&", i) or command.startswith("||", i):
            parts.append(("".join(buf).strip(), before))
            buf, before = [], "seq"
            i += 2
            continue
        if char in ";\n":
            parts.append(("".join(buf).strip(), before))
            buf, before = [], "seq"
            i += 1
            continue
        if char == "|":
            parts.append(("".join(buf).strip(), before))
            buf, before = [], "pipe"
            i += 1
            continue
        buf.append(char)
        i += 1
    parts.append(("".join(buf).strip(), before))
    return [(text, sep) for text, sep in parts if text or sep == "pipe"]


def _substitutions(command):
    """Find $(...) and `...` payloads that a shell would execute (outside '')."""
    found, i, quote = [], 0, None
    while i < len(command):
        char = command[i]
        if quote == "'":
            if char == "'":
                quote = None
            i += 1
            continue
        if quote == '"':
            if char == "\\":
                i += 2
                continue
            if char == '"':
                quote = None
                i += 1
                continue
        else:
            if char in "'\"":
                quote = char
                i += 1
                continue
            if char == "\\":
                i += 2
                continue
        if command.startswith("$(", i):
            depth, j = 1, i + 2
            while j < len(command) and depth:
                if command[j] == "(":
                    depth += 1
                elif command[j] == ")":
                    depth -= 1
                j += 1
            found.append(command[i + 2:j - 1])
            i = j
            continue
        if char == "`":
            j = command.find("`", i + 1)
            if j == -1:
                break
            found.append(command[i + 1:j])
            i = j + 1
            continue
        i += 1
    return found


def unwrap(argv):
    """Strip wrappers (`sudo -u root`, `env FOO=1`, `timeout 5`) and sh -c."""
    argv = list(argv)
    for _ in range(12):
        if not argv:
            return []
        head = _basename(argv[0])
        if head in SHELLS or head in INTERPRETERS:
            for i in range(1, len(argv)):
                word = argv[i]
                if word in ("-c", "--command", "-e", "--eval") or (
                    word.startswith("-") and not word.startswith("--")
                    and "c" in word[1:]
                ):
                    argv = _words(" ".join(argv[i + 1:]))
                    break
            else:
                return argv
            continue
        if head == "eval":
            argv = _words(" ".join(argv[1:]))
            continue
        if head in WRAPPERS:
            rest = argv[1:]
            consumes = ARG_FLAGS.get(head, set())
            i = 0
            while i < len(rest):
                word = rest[i]
                if head == "env" and not word.startswith("-") and "=" in word:
                    i += 1
                    continue
                if word.startswith("-"):
                    i += 2 if word in consumes and i + 1 < len(rest) else 1
                    continue
                break
            if head == "timeout" and i < len(rest) and re.fullmatch(
                r"\d+(?:\.\d+)?[smhd]?", rest[i]
            ):
                i += 1
            if head in ("flock", "chroot") and i < len(rest) and not rest[i].startswith("-"):
                i += 1
            if i >= len(rest):
                return []
            argv = rest[i:]
            continue
        return argv
    return argv


# --------------------------------------------------------------------------- #
# destructive-shape checks
# --------------------------------------------------------------------------- #

def _expand(path):
    return os.path.expandvars(os.path.expanduser(path))


def _is_root(path):
    path = os.path.normpath(path)
    drive, tail = os.path.splitdrive(path)
    return tail in ("\\", "/", "")


def _parent_is_root(path):
    path = os.path.normpath(path)
    drive, _ = os.path.splitdrive(path)
    parent = os.path.dirname(path)
    root = drive + os.sep if drive else os.sep
    return parent in (root, "/")


def _dangerous_rm(args, cwd):
    flags = [a for a in args if a.startswith("-") and a != "-"]
    paths = [a for a in args if not a.startswith("-")]
    recursive = any(
        flag == "--recursive" or (not flag.startswith("--") and "r" in flag[1:].lower())
        for flag in flags
    )
    if not recursive or not paths:
        return None

    home = os.path.normpath(_expand("~"))
    cwd_norm = os.path.normpath(cwd)
    for raw in paths:
        if raw in ("*", "./*"):
            return ("recursive delete of everything in the current directory",
                    "delete the specific paths you mean")
        if raw in ("~/*", "$HOME/*", "${HOME}/*"):
            return (f"recursive delete of the whole home directory ({raw})",
                    "delete a scoped path such as ./dist")

        expanded = _expand(raw)
        if expanded in ("~", "$HOME", "${HOME}"):
            return ("recursive delete of the entire home directory",
                    "delete a subdirectory of it instead")
        if expanded.startswith("./"):
            expanded = expanded[2:]
        if os.path.isabs(expanded):
            resolved = os.path.normpath(expanded)
        else:
            resolved = os.path.normpath(os.path.join(cwd_norm, expanded))

        if resolved == home:
            return ("recursive delete of the entire home directory",
                    "delete a subdirectory of it instead")
        posix = resolved.replace("\\", "/")
        if _is_root(resolved) or posix in SYSTEM_DIRS or any(
            posix == p or posix.startswith(p + "/") for p in SYSTEM_PREFIXES
        ):
            return (f"recursive delete of a system directory ({raw})",
                    "delete a scoped path such as ./dist")
        if _parent_is_root(resolved):
            return (f"recursive delete of a top-level directory ({raw})",
                    "delete a subdirectory of it instead")
        if resolved == cwd_norm:
            return ("recursive delete of the current working directory",
                    "delete a subdirectory such as ./dist")
        if cwd_norm.startswith(resolved.rstrip("\\/") + os.sep):
            return (f"recursive delete of an ancestor of the project ({raw})",
                    "delete a subdirectory such as ./dist")
    return None


def _git_danger(words):
    args = words[1:]
    i = 0
    while i < len(args) and args[i].startswith("-"):
        if args[i] in ("-C", "--git-dir", "--work-tree", "--namespace", "-c", "--config") and i + 1 < len(args):
            i += 2
        else:
            i += 1
    if i >= len(args):
        return None
    sub, rest = args[i].lower(), args[i + 1:]
    if sub == "push":
        for arg in rest:
            if arg in ("--force", "-f"):
                return ("force-push rewrites remote history",
                        "git push --force-with-lease")
            if arg.startswith("-") and not arg.startswith("--") and "f" in arg[1:]:
                return (f"force-push ({arg}) rewrites remote history",
                        "git push --force-with-lease")
            if arg.startswith("+"):
                return (f"force-push refspec ({arg}) rewrites remote history",
                        "push the branch without the leading +")
    if sub == "reset" and "--hard" in rest:
        return ("git reset --hard discards uncommitted work",
                "git stash, or git reset --soft HEAD~1")
    if sub == "clean":
        flags = [a for a in rest if a.startswith("-")]
        dry = any(a in ("-n", "--dry-run") or (not a.startswith("--") and "n" in a[1:])
                  for a in flags)
        forced = any(a == "--force" or (not a.startswith("--") and ("f" in a[1:] or "x" in a[1:]))
                     for a in flags)
        if forced and not dry:
            return ("git clean deletes untracked/ignored files for good",
                    "preview with git clean -nd")
    if sub == "checkout" and "--" in rest and rest[rest.index("--") + 1:] == ["."]:
        return ("git checkout -- . discards every unstaged change",
                "git stash before switching")
    return None


def _sql_reason(sql):
    text = re.sub(r"/\*.*?\*/", " ", sql, flags=re.S)
    text = re.sub(r"--[^\n]*", " ", text)
    text = " ".join(text.split())
    if re.search(r"\bDROP\s+(?:TABLE|DATABASE|SCHEMA|INDEX|VIEW)\b", text, re.I):
        return ("DROP destroys a table/database/schema and its data",
                "copy the table first: CREATE TABLE t_backup AS SELECT * FROM t")
    if re.search(r"\bTRUNCATE\b", text, re.I):
        return ("TRUNCATE empties a table with no undo",
                "DELETE FROM t WHERE … or back it up first")
    if re.search(r"\bDELETE\s+FROM\b", text, re.I) and not re.search(r"\bWHERE\b", text, re.I):
        return ("DELETE FROM without a WHERE clause empties the whole table",
                "add a WHERE clause, or SELECT the rows first")
    if re.search(r"\bALTER\s+TABLE\b", text, re.I):
        return ("ALTER TABLE can rewrite or drop columns",
                "write a migration and test it on a copy")
    return None


FORK_BOMB = re.compile(r":\s*\(\s*\)\s*\{.*:.*\|.*:.*&.*\}")


def _segment_reason(head, words, args, segment, cwd):
    if head == "rm":
        return _dangerous_rm(args, cwd)
    if head == "git":
        return _git_danger(words)
    if head == "mv":
        dest = args[-1] if args else ""
        if dest in ("/", "~", "$HOME", "${HOME}", "/*"):
            return ("moving a tree onto / or $HOME wrecks the filesystem",
                    "move into a specific directory")
        return None
    if head in ("chmod", "chown"):
        recursive = any(
            a == "--recursive" or (not a.startswith("--") and "r" in a[1:].lower())
            for a in args if a.startswith("-")
        )
        if recursive and any(a in ("/", "~") for a in args if not a.startswith("-")):
            return (f"recursive {head} on / rewrites system permissions",
                    "run it on the project directory")
        return None
    if head in ("dd",) and any(a.startswith("of=/dev/") for a in args):
        return ("dd writing to a block device wipes it",
                "write to a file inside the repo instead")
    if re.fullmatch(r"mkfs(\.\w+)?", head):
        return ("mkfs reformats a filesystem", "use a loopback image file")
    if head in ("shutdown", "reboot", "poweroff", "halt"):
        return ("shutting the machine down kills this session", "ask the user first")
    if head == "killall":
        return ("killall kills every process with that name", "target one PID")
    if head == "kill" and "-9" in args and "-1" in args:
        return ("kills every process the user owns", "target one PID")
    if head == "find" and ("-delete" in args or "-exec" in args):
        if "-delete" in args:
            return ("find -delete removes matching files", "preview with find … -print first")
        exec_at = args.index("-exec")
        if exec_at + 1 < len(args) and _basename(args[exec_at + 1]) in ("rm", "shred"):
            return ("find -exec rm deletes matching files", "preview with find … -print first")
        return None
    if head == "truncate" and "-s" in args and any(a.startswith(("/etc", "/usr", "/bin")) for a in args):
        return ("truncating a system file breaks the OS", "truncate a project log instead")
    if head in SQL_CLIENTS:
        return _sql_reason(segment if " " not in segment else " ".join(args))
    if head in SQL_KEYWORDS:
        return _sql_reason(segment)
    if head in ("xargs", "parallel"):
        rest = [a for a in args if not a.startswith("-")]
        if rest and _basename(rest[0]) == "rm":
            return ("xargs rm deletes whatever it receives", "list the files explicitly")
        return None
    return None


# --------------------------------------------------------------------------- #
# top-level check
# --------------------------------------------------------------------------- #

def check(command, cwd=None):
    """Return (reason, safer) for the first destructive command, else None."""
    if not isinstance(command, str) or not command.strip():
        return None
    cwd = cwd or os.getcwd()

    for inner in _substitutions(command):
        hit = check(inner, cwd)
        if hit:
            return hit

    previous_head = None
    for segment, separator in split_segments(command):
        words = _words(segment)
        if not words:
            previous_head = None
            continue
        words = unwrap(words)
        if not words:
            previous_head = None
            continue
        head = _basename(words[0])
        if separator == "pipe" and previous_head in REMOTE_FETCHERS and head in SHELLS:
            return ("piping a remote script straight into a shell executes untrusted code",
                    "download it, read it, then run it")
        hit = _segment_reason(head, words, words[1:], segment, cwd)
        if hit:
            return hit
        previous_head = head

    if FORK_BOMB.search(command):
        return ("fork bomb", "never")
    return None


def record_block(command, reason, cwd):
    """Append to ~/.claude/hooks/blocked.log; never let logging break the hook."""
    path = os.path.expanduser(os.environ.get("BLOCK_DESTRUCTIVE_LOG") or DEFAULT_LOG)
    try:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        project = cwd
        stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with open(path, "a", encoding="utf-8", newline="\n") as handle:
            handle.write(
                f"{stamp} | {project} | {json.dumps(command, ensure_ascii=False)} | {reason}\n"
            )
    except OSError as exc:
        sys.stderr.write(f"warning: could not write {path}: {exc}\n")


def main():
    payload = read_payload()
    command = extract_command(payload)
    if command is None:
        return 0
    cwd = str(payload.get("cwd") or os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())
    hit = check(command, cwd)
    if not hit:
        return 0

    reason, safer = hit
    message = (
        "Blocked by block-destructive-bash hook.\n"
        f"Why: {reason}\n"
        f"Safer: {safer}\n"
        f"Command: {command.strip()[:300]}"
    )
    record_block(command, reason, cwd)
    sys.stderr.write(message + "\n")
    return EXIT_BLOCK


if __name__ == "__main__":
    sys.exit(main())
