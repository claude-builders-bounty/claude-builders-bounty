#!/usr/bin/env python3
"""Claude Code PreToolUse guard for selected destructive Bash commands.

This is a conservative text-level guard, not a complete shell or SQL parser.
It intentionally fails open for malformed hook input and non-Bash tools.
"""
from __future__ import annotations

import json
import os
import re
import shlex
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

DEFAULT_LOG_FILE = Path.home() / ".claude" / "hooks" / "blocked.log"
LOG_ENV_VAR = "CLAUDE_HOOK_LOG_PATH"

WRAPPER_COMMANDS = {"sudo", "command", "builtin", "env", "nohup", "timeout"}
SAFE_TEXT_COMMANDS = {
    "echo", "printf", "grep", "egrep", "fgrep", "rg", "ripgrep",
    "cat", "less", "more", "head", "tail", "sed", "awk",
}
SHELL_COMMANDS = {"sh", "bash", "dash", "zsh"}


def _shell_segments(command: str) -> list[list[str]]:
    """Tokenize shell text without executing it, then split at common operators."""
    try:
        lexer = shlex.shlex(command, posix=True, punctuation_chars=";&|()")
        lexer.whitespace_split = True
        lexer.commenters = "#"
        tokens = list(lexer)
    except ValueError:
        # Unbalanced quoting: retain a best-effort single segment.
        return [command.split()]

    segments: list[list[str]] = []
    current: list[str] = []
    for token in tokens:
        if token and all(char in ";&|()" for char in token):
            if current:
                segments.append(current)
                current = []
        else:
            current.append(token)
    if current:
        segments.append(current)
    return segments


def _unwrap_command(tokens: list[str]) -> tuple[str | None, list[str]]:
    """Return the executable and its arguments after common command wrappers."""
    index = 0
    while index < len(tokens):
        name = Path(tokens[index]).name
        if name in WRAPPER_COMMANDS:
            index += 1
            while index < len(tokens) and tokens[index].startswith("-"):
                option = tokens[index]
                index += 1
                if option in {"-u", "--user", "-g", "--group", "-t", "--timeout"} and index < len(tokens):
                    index += 1
            continue
        if re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", tokens[index]):
            index += 1
            continue
        break
    if index >= len(tokens):
        return None, []
    return Path(tokens[index]).name, tokens[index + 1:]


def _is_rm_rf(executable: str | None, args: list[str]) -> bool:
    if executable != "rm":
        return False
    recursive = False
    force = False
    for arg in args:
        if arg == "--":
            break
        if arg == "--recursive":
            recursive = True
        elif arg == "--force":
            force = True
        elif arg.startswith("-") and not arg.startswith("--"):
            flags = arg[1:]
            recursive = recursive or "r" in flags or "R" in flags
            force = force or "f" in flags
    return recursive and force


def _sql_payloads(executable: str | None, args: list[str], original_segment: list[str]) -> Iterable[str]:
    """Extract likely SQL input, avoiding false positives from echo/grep/etc."""
    if executable is None or executable in SAFE_TEXT_COMMANDS:
        return ()

    joined = " ".join(original_segment)
    if re.match(r"(?is)^\s*(?:DROP\s+TABLE|TRUNCATE\b|DELETE\s+FROM)\b", joined):
        return (joined,)

    if executable in {"psql", "mysql", "mariadb"}:
        payloads: list[str] = []
        take_next = False
        for arg in args:
            if take_next:
                payloads.append(arg)
                take_next = False
            elif arg in {"-c", "-e", "--execute"}:
                take_next = True
            elif arg.startswith("--execute="):
                payloads.append(arg.split("=", 1)[1])
        return tuple(payloads)

    if executable == "sqlite3":
        return tuple(args[1:]) if len(args) > 1 else ()

    if executable in SHELL_COMMANDS:
        for index, arg in enumerate(args[:-1]):
            if arg == "-c":
                return tuple(" ".join(segment) for segment in _shell_segments(args[index + 1]))
    return ()


def _sql_violation(sql: str) -> tuple[str, str] | None:
    if re.search(r"\bDROP\s+TABLE\b", sql, re.IGNORECASE):
        return "DROP TABLE", "DROP TABLE permanently removes a database table."
    if re.search(r"\bTRUNCATE\s+(?:TABLE\s+)?[\w"`\[.]", sql, re.IGNORECASE):
        return "TRUNCATE", "TRUNCATE removes all rows from a database table."

    for match in re.finditer(r"\bDELETE\s+FROM\b", sql, re.IGNORECASE):
        statement_end = sql.find(";", match.start())
        statement = sql[match.start(): statement_end if statement_end >= 0 else len(sql)]
        if not re.search(r"\bWHERE\b", statement, re.IGNORECASE):
            return "DELETE without WHERE", "DELETE FROM without WHERE can delete every row. Add a WHERE clause."
    return None


def detect_violation(command: str) -> tuple[str, str] | None:
    """Return (rule, reason) for the first detected destructive command."""
    for segment in _shell_segments(command):
        executable, args = _unwrap_command(segment)

        if _is_rm_rf(executable, args):
            return "rm -rf", "Recursive forced removal can irreversibly delete files."

        if executable == "git":
            push_index = next((index for index, arg in enumerate(args) if arg == "push"), None)
            if push_index is not None:
                push_args = args[push_index + 1:]
                if any(arg.startswith("--force") or arg == "-f" or (arg.startswith("-") and not arg.startswith("--") and "f" in arg[1:]) for arg in push_args):
                    return "git push --force", "Force-pushing can overwrite remote Git history. Review the remote state first."

        for sql in _sql_payloads(executable, args, segment):
            violation = _sql_violation(sql)
            if violation:
                return violation
    return None


def _write_log(log_file: Path, timestamp: str, command: str, project_path: str, rule: str) -> None:
    log_file.parent.mkdir(parents=True, exist_ok=True)
    entry = {
        "timestamp": timestamp,
        "rule": rule,
        "command": command,
        "project_path": project_path,
    }
    with log_file.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(entry, ensure_ascii=False) + "\n")


def handle_payload(payload: object, log_file: Path | None = None) -> dict | None:
    """Return a Claude Code deny response, or None when no rule matches."""
    if not isinstance(payload, dict) or payload.get("tool_name") != "Bash":
        return None
    tool_input = payload.get("tool_input")
    if not isinstance(tool_input, dict):
        return None
    command = tool_input.get("command")
    if not isinstance(command, str) or not command.strip():
        return None

    violation = detect_violation(command)
    if violation is None:
        return None

    rule, reason = violation
    timestamp = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    project_path = payload.get("cwd")
    if not isinstance(project_path, str) or not project_path:
        project_path = os.getcwd()

    target_log = log_file or Path(os.environ.get(LOG_ENV_VAR, DEFAULT_LOG_FILE))
    try:
        _write_log(target_log, timestamp, command, project_path, rule)
        log_note = f" Logged to {target_log}."
    except OSError as error:
        log_note = f" WARNING: audit log could not be written ({error})."

    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": f"Blocked {rule}: {reason}{log_note}",
        }
    }


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return 0

    response = handle_payload(payload)
    if response is not None:
        sys.stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
