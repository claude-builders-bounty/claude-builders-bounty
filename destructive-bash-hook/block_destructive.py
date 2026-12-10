#!/usr/bin/env python3
"""Claude Code PreToolUse hook — blocks destructive bash commands.

Intercepts Bash tool calls, rejects any command whose text matches a known
destructive pattern, logs the attempt, and explains the rejection to Claude
via stderr + exit code 2 (the documented "block" contract for hooks).

Blocked by default:
    * rm with both recursive and force flags (any spelling: -rf, -fr, -r -f, --recursive --force)
    * SQL: DROP TABLE, TRUNCATE, DELETE FROM without a WHERE clause
    * git push --force  (note: --force-with-lease is deliberately allowed)

Install: see README.md in this folder. Pure Python 3 standard library.

Exit contract:
    0  allow (no output) — used for every non-Bash tool and for malformed input,
       so a broken hook can never wedge a session
    2  block — stderr is shown to Claude as the reason
"""

from __future__ import annotations

import datetime
import json
import os
import re
import shlex
import sys

LOG_PATH = os.path.join(os.path.expanduser("~"), ".claude", "hooks", "blocked.log")

_SHELL_WRAPPERS = {"bash", "sh", "zsh", "dash", "ksh"}


def _iter_command_strings(command: str, depth: int = 0):
    """Yield the command text itself plus any nested shell -c payloads."""
    yield command
    if depth >= 3:
        return
    try:
        tokens = shlex.split(command)
    except ValueError:
        return
    for i, tok in enumerate(tokens):
        base = os.path.basename(tok).lower()
        if base in _SHELL_WRAPPERS or tok in ("-c", "-lc", "-ic"):
            for nxt in tokens[i + 1:]:
                if not nxt.startswith("-"):
                    yield from _iter_command_strings(nxt, depth + 1)
                    break


_RM_PREVIOUS_ALLOWED = {
    None, "sudo", "env", "command", "xargs", "&&", "||", ";", "|", "&",
    "-exec", "exec", "do", "then", "else", "elif", "(",
}


def _in_command_position(prev_token: str | None) -> bool:
    if prev_token in _RM_PREVIOUS_ALLOWED:
        return True
    # env-style assignments before the command: FOO=1 rm -rf ...
    return bool(prev_token and re.fullmatch(r"[A-Za-z_]\w*=\S*", prev_token))


def _find_rm_with_recursive_and_force(tokens: list[str]) -> bool:
    """True if an `rm` invocation sits in command position AND carries both recursive and force flags."""
    for i, tok in enumerate(tokens):
        if os.path.basename(tok).lower() != "rm":
            continue
        prev = tokens[i - 1] if i > 0 else None
        if not _in_command_position(prev):
            continue  # e.g. the literal "rm -rf" inside echo or a commit message
        has_r = has_f = False
        for flag in tokens[i + 1:]:
            if not flag.startswith("-"):
                break  # first real argument reached; stop scanning flags
            if flag in ("--recursive",):
                has_r = True
            elif flag in ("--force",):
                has_f = True
            else:
                letters = flag.lstrip("-")
                if "r" in letters or "R" in letters:
                    has_r = True
                if "f" in letters or "F" in letters:
                    has_f = True
        if has_r and has_f:
            return True
    return False


def _git_push_force(tokens: list[str]) -> bool:
    """True if a `git ... push --force` invocation is present (exact-token match).

    Tolerates git global flags between the two words. `--force-with-lease` is
    a distinct token and is deliberately NOT matched — it's the safe variant.
    """
    for i, tok in enumerate(tokens):
        if os.path.basename(tok).lower() != "git":
            continue
        window = tokens[i + 1:i + 7]
        if "push" in window and "--force" in window:
            return True
    return False


def inspect(command: str) -> str | None:
    """Return a block reason if the command is destructive, else None."""
    # Scan the command and any nested shell (-c) payloads.
    nested = list(_iter_command_strings(command))
    for text in nested:
        try:
            nested_tokens = shlex.split(text)
        except ValueError:
            nested_tokens = text.split()
        if _find_rm_with_recursive_and_force(nested_tokens):
            return ("Blocked: this looks like `rm` with both recursive AND force flags, "
                    "which can delete directories irreversibly. Re-run without -f if you "
                    "really mean it, or move the files to a trash folder first.")
        if _git_push_force(nested_tokens):
            return ("Blocked: `git push --force` rewrites remote history and can erase "
                    "other people's commits. Use `git push --force-with-lease` (safer) "
                    "or push to a new branch.")

    haystack = "\n".join(nested)

    if re.search(r"\bDROP\s+TABLE\b", haystack, re.IGNORECASE):
        return ("Blocked: DROP TABLE removes a table and all its data permanently. "
                "Consider a migration that renames or archives the table first, or "
                "scope the statement carefully before re-running.")
    if re.search(r"\bTRUNCATE\b", haystack, re.IGNORECASE):
        return ("Blocked: TRUNCATE empties a table without a WHERE clause — every row "
                "goes. If you meant to delete a filtered subset, use DELETE FROM ... WHERE ...")
    delete_from = re.search(r"\bDELETE\s+FROM\b", haystack, re.IGNORECASE)
    if delete_from and not re.search(r"\bWHERE\b", haystack, re.IGNORECASE):
        return ("Blocked: DELETE FROM without WHERE would empty the entire table. "
                "Add a WHERE clause, or TRUNCATE deliberately if that is truly the intent.")
    return None


def _log_blocked(command: str, cwd: str) -> None:
    timestamp = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    line = f"{timestamp}\t{command[:500]}\t{cwd}\n"
    try:
        os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
        with open(LOG_PATH, "a", encoding="utf-8") as fh:
            fh.write(line)
    except OSError:
        pass  # logging must never break the session


def _settings_path() -> str:
    return os.path.join(os.path.expanduser("~"), ".claude", "settings.json")


def _install(enable: bool) -> int:
    """Idempotently add/remove the PreToolUse hook entry in ~/.claude/settings.json."""
    path = _settings_path()
    hook_cmd = f'"{sys.executable}" "{os.path.abspath(__file__)}"'
    entry = {"matcher": "Bash", "hooks": [{"type": "command", "command": hook_cmd}]}
    settings = {}
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as fh:
                settings = json.load(fh)
        except (json.JSONDecodeError, OSError) as exc:
            print(f"error: could not read {path}: {exc}", file=sys.stderr)
            return 1
        import shutil
        try:
            shutil.copy2(path, path + ".bak")
        except OSError:
            pass  # backup is best-effort
    hooks = settings.setdefault("hooks", {})
    pre = hooks.get("PreToolUse")
    if not isinstance(pre, list):
        pre = []
    marker = os.path.basename(__file__)
    pre = [e for e in pre if marker not in json.dumps(e)]
    if enable:
        pre.append(entry)
    hooks["PreToolUse"] = pre
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(settings, fh, indent=2)
            fh.write("\n")
    except OSError as exc:
        print(f"error: could not write {path}: {exc}", file=sys.stderr)
        return 1
    print(("Installed" if enable else "Removed")
          + f" PreToolUse hook in {path} (unrelated settings preserved)")
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = argv or sys.argv[1:]

    # Self-install modes: manage the PreToolUse entry in ~/.claude/settings.json.
    if argv and argv[0] == "--install":
        return _install(True)
    if argv and argv[0] == "--uninstall":
        return _install(False)

    # --selftest / direct-argument mode: python block_destructive.py <command...>
    # Lets humans (and the test suite) exercise the same code path without
    # the Claude Code JSON plumbing.
    if argv and argv[0] == "--":
        argv = argv[1:]
    if argv:
        command = " ".join(argv)
        reason = inspect(command)
        if reason:
            _log_blocked(command, os.getcwd())
            print(reason, file=sys.stderr)
            return 2
        return 0

    # Hook mode: read the PreToolUse JSON payload from stdin.
    try:
        payload = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        return 0  # malformed input: fail open, never wedge the session

    if payload.get("tool_name") != "Bash":
        return 0

    command = (payload.get("tool_input") or {}).get("command") or ""
    if not command.strip():
        return 0

    reason = inspect(command)
    if reason:
        _log_blocked(command, payload.get("cwd") or os.getcwd())
        print(reason, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
