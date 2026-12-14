#!/usr/bin/env python3
"""block_destructive.py - Claude Code PreToolUse hook that blocks destructive
shell commands.

Submission for the bounty "claude-builders-bounty #3":
HOOK: Pre-tool-use hook that blocks destructive bash commands.
See README.md in this folder for installation and details.

Blocked patterns (Bash tool and PowerShell tool):
  * rm -rf / rm -fr / rm --recursive --force   (recursive + force removal)
  * Remove-Item -Recurse -Force and its rm/del/... aliases (PowerShell)
  * git push --force / git push -f             (--force-with-lease is allowed)
  * DROP TABLE ...                             (DB client or bare statement)
  * TRUNCATE ...                               (DB client or bare statement)
  * DELETE FROM ... without a WHERE clause     (DB client or bare statement)

Parsing is conservative on purpose: the dangerous text is NOT blocked when it
only appears in comments, in quoted strings of commands that do not execute
it (echo, printf, grep, git commit -m, ...) or as plain data. Text that is
really executed is analysed recursively: $(...), `...`, sh -c "...",
eval "...", xargs ..., docker/kubectl exec ..., bash heredocs, PowerShell
here-strings.

Hook protocol (https://code.claude.com/docs/en/hooks):
  * the event JSON arrives on stdin:
    {"session_id": ..., "cwd": ..., "hook_event_name": "PreToolUse",
     "tool_name": "Bash", "tool_input": {"command": "..."}}
  * exit 0 -> no decision, the normal permission flow applies
  * exit 2 -> the tool call is blocked, the stderr message is fed back
              to Claude

Standalone checks (useful for testing the rules):
  python block_destructive.py --check "rm -rf /tmp/x"
  python block_destructive.py --check --shell powershell "Remove-Item C:\\tmp -Recurse -Force"

Install in two commands (see README.md):
  cp block_destructive.py ~/.claude/hooks/
  python3 ~/.claude/hooks/block_destructive.py --install

Environment variables:
  BLOCK_DESTRUCTIVE_LOG       path of the blocked-command log
                              (default: ~/.claude/hooks/blocked.log)
  BLOCK_DESTRUCTIVE_DISABLE=1 escape hatch: the hook exits 0 without
                              analysing anything (emergency off switch)
"""

import argparse
import json
import os
import platform
import re
import shlex
import shutil
import sys
from datetime import datetime
from pathlib import Path

HOOK_NAME = "block-destructive"
DISABLE_ENV = "BLOCK_DESTRUCTIVE_DISABLE"
LOG_ENV = "BLOCK_DESTRUCTIVE_LOG"
DEFAULT_LOG_PATH = Path.home() / ".claude" / "hooks" / "blocked.log"
DEFAULT_SETTINGS_PATH = Path.home() / ".claude" / "settings.json"
DEFAULT_HOOK_SCRIPT = Path.home() / ".claude" / "hooks" / "block_destructive.py"

WORD, OP, NL = "word", "op", "nl"

ASSIGN_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")

# Words that only prefix the real command; we skip them when looking for the
# executable of a simple command.
PREFIX_WRAPPERS = {
    "sudo", "doas", "command", "builtin", "exec", "nohup", "nice",
    "ionice", "stdbuf", "time", "env", "watch", "!",
}
# sudo/doas options that consume the next word as their value.
SUDO_VALUE_FLAGS = {"-u", "-U", "-g", "-G", "-h", "-r", "-C", "-D"}
SUDO_VALUE_PREFIXES = ("--user", "--group", "--host", "--role", "--chdir")

# Shell wrappers: with -c/-Command their operand is executed, so we analyse
# it recursively.
BASH_SHELLS = {"sh", "bash", "zsh", "ksh", "dash", "ash", "fish", "busybox"}
PS_SHELLS = {"powershell", "pwsh"}

# Executables whose arguments are treated as SQL.
DB_CLIENTS = {
    "psql", "mysql", "mysqlsh", "mariadb", "sqlite3", "sqlcmd", "osql",
    "isql", "duckdb", "clickhouse-client", "clickhouse", "invoke-sqlcmd",
    "invoke-dbaquery", "invoke-sqlazurequery", "invoke-sqlserverquery",
}

# PowerShell cmdlets/aliases that remove items (Remove-Item and friends).
PS_REMOVE_ITEMS = {"remove-item", "rm", "del", "erase", "rd", "rmdir", "ri"}

SEGMENT_BREAK_OPS = {";", "|", "||", "&&", "&"}


class Word:
    """One shell word. `text` is the value after removing quotes; `quoted`
    marks that the word contained quotes; `subs` holds the command
    substitutions found inside it ($( ... ) or ` ... `), which DO execute."""

    __slots__ = ("text", "quoted", "subs")

    def __init__(self, text, quoted=False, subs=None):
        self.text = text
        self.quoted = bool(quoted)
        self.subs = subs or []


# --------------------------------------------------------------------------
# low-level scanning helpers (shared by both tokenizers)
# --------------------------------------------------------------------------

def _read_single_quote(text, i, double_dollar=False):
    """Read a '...' string starting at the opening quote at i.
    Returns (content, index_after). Bash has no escapes inside; PowerShell
    escapes a quote by doubling it (handled by the caller via its own loop,
    so here we just find the closing quote)."""
    j = text.find("'", i + 1)
    if j == -1:
        return text[i + 1:], len(text)
    return text[i + 1:j], j + 1


def _find_backtick_end(text, i):
    """Index of the closing backtick of a `...` substitution starting at i."""
    j = i + 1
    n = len(text)
    while j < n:
        if text[j] == "\\":
            j += 2
            continue
        if text[j] == "`":
            return j
        j += 1
    return n


def _read_double_quote(text, i, ps=False):
    """Read a "..." string starting at the opening quote at i.
    In bash mode: \\ escapes the next char, $(...) and `...` are recorded as
    executed substitutions. In ps mode: backtick escapes, $(...) substitutions.
    Returns (content, subs, index_after)."""
    parts = []
    subs = []
    j = i + 1
    n = len(text)
    while j < n:
        c = text[j]
        if c == '"':
            return "".join(parts), subs, j + 1
        if not ps and c == "\\" and j + 1 < n:
            nc = text[j + 1]
            if nc == "\n":
                j += 2
                continue
            parts.append(nc)
            j += 2
            continue
        if ps and c == "`" and j + 1 < n:
            parts.append(text[j + 1])
            j += 2
            continue
        if c == "$" and text[j + 1:j + 2] == "(":
            k = _find_paren_close(text, j + 1)
            subs.append(text[j + 2:k])
            j = k + 1
            continue
        if not ps and c == "`":
            k = _find_backtick_end(text, j)
            subs.append(text[j + 1:k])
            j = k + 1
            continue
        parts.append(c)
        j += 1
    return "".join(parts), subs, n


def _find_paren_close(text, start):
    """Index of the ')' matching the '(' at `start`, quote-aware.
    Returns len(text) when unbalanced."""
    depth = 0
    i = start
    n = len(text)
    while i < n:
        c = text[i]
        if c == "'":
            _, i = _read_single_quote(text, i)
            continue
        if c == '"':
            _, _, i = _read_double_quote(text, i)
            continue
        if c == "\\":
            i += 2
            continue
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return n


def _scan_word(text, i, ps=False):
    """Scan a bare word starting at i (no leading whitespace handling).
    Returns (text_value, index_after, quoted)."""
    parts = []
    quoted = False
    n = len(text)
    while i < n:
        c = text[i]
        if c in " \t\r\n" or (not ps and c in ";|&"):
            break
        if c == "'":
            content, i = _read_single_quote(text, i)
            parts.append(content)
            quoted = True
            continue
        if c == '"':
            content, _subs, i = _read_double_quote(text, i, ps=ps)
            parts.append(content)
            quoted = True
            continue
        if c == "\\":
            if i + 1 < n:
                parts.append(text[i + 1])
                i += 2
                continue
            parts.append(c)
            i += 1
            continue
        parts.append(c)
        i += 1
    return "".join(parts), i, quoted


# --------------------------------------------------------------------------
# tokenizers
# --------------------------------------------------------------------------

def tokenize_bash(text):
    """Tokenize a bash command string into WORD/OP/NL tokens.

    Conservative choices:
      * '#' starts a comment only at the beginning of a word;
      * quoted content is kept as literal text (marked quoted=True);
      * $(...) and `...` are recorded as executed substitutions (subs);
      * heredoc bodies are tokenized and appended to the current command
        (without newlines between body lines) so that e.g.
        `sqlite3 db <<EOF ... EOF` keeps its SQL together;
      * line continuations (backslash-newline) join the lines.
    """
    tokens = []
    i = 0
    n = len(text)
    parts, quoted, subs = [], False, []
    word_start = True

    def flush():
        nonlocal parts, quoted, subs
        if parts or quoted or subs:
            tokens.append(Word("".join(parts), quoted, subs))
        parts, quoted, subs = [], False, []

    while i < n:
        c = text[i]
        if c == "\n":
            flush()
            tokens.append((NL,))
            word_start = True
            i += 1
            continue
        if c in " \t\r\f\v":
            flush()
            word_start = True
            i += 1
            continue
        if c == "#" and word_start:
            j = text.find("\n", i)
            i = n if j == -1 else j
            continue
        if c == "\\":
            if i + 1 < n and text[i + 1] == "\n":
                i += 2
                word_start = False
                continue
            if i + 1 < n:
                parts.append(text[i + 1])
                i += 2
                continue
            parts.append(c)
            i += 1
            continue
        if c == "'":
            content, i = _read_single_quote(text, i)
            parts.append(content)
            quoted = True
            word_start = False
            continue
        if c == '"':
            content, sub_list, i = _read_double_quote(text, i)
            parts.append(content)
            quoted = True
            subs.extend(sub_list)
            word_start = False
            continue
        if c == "`":
            j = _find_backtick_end(text, i)
            subs.append(text[i + 1:j])
            i = j + 1
            word_start = False
            continue
        if c == "$" and text[i + 1:i + 2] == "(":
            j = _find_paren_close(text, i + 1)
            subs.append(text[i + 2:j])
            i = j + 1
            word_start = False
            continue
        if c == "$":
            j = i + 1
            if j < n and text[j] == "{":
                k = text.find("}", j)
                j = n if k == -1 else k + 1
            else:
                while j < n and (text[j].isalnum() or text[j] == "_"):
                    j += 1
            parts.append(text[i:j])
            i = j
            word_start = False
            continue
        if c in ";|&":
            flush()
            if text[i + 1:i + 2] == c:
                tokens.append((OP, c * 2))
                i += 2
            else:
                tokens.append((OP, c))
                i += 1
            word_start = True
            continue
        if c in "()":
            flush()
            tokens.append((OP, c))
            i += 1
            word_start = True
            continue
        if c == "<":
            flush()
            if text[i + 1:i + 2] == "<":
                if text[i + 2:i + 3] == "<":
                    tokens.append((OP, "<<<"))
                    i += 3
                    word_start = True
                    continue
                # heredoc: << or <<-
                strip_tabs = text[i + 2:i + 3] == "-"
                i += 3 if strip_tabs else 2
                word_start = True
                delim, i, _q = _scan_word(text, i)
                # skip the rest of the current line
                j = text.find("\n", i)
                i = n if j == -1 else j
                body_lines = []
                while i < n:
                    if text[i] == "\n":
                        i += 1
                    j = text.find("\n", i)
                    line = text[i:(n if j == -1 else j)]
                    i = n if j == -1 else j + 1
                    candidate = line.lstrip("\t") if strip_tabs else line
                    if candidate == delim:
                        break
                    body_lines.append(line)
                if body_lines:
                    body_tokens = tokenize_bash("\n".join(body_lines))
                    tokens.extend(t for t in body_tokens if not (isinstance(t, tuple) and t[0] == NL))
                word_start = True
                continue
            tokens.append((OP, c))
            i += 1
            word_start = True
            continue
        if c == ">":
            flush()
            if text[i + 1:i + 2] == ">":
                tokens.append((OP, ">>"))
                i += 2
            else:
                tokens.append((OP, ">"))
                i += 1
            word_start = True
            continue
        parts.append(c)
        i += 1
        word_start = False
    flush()
    return tokens


def tokenize_powershell(text):
    """Tokenize a PowerShell command string into WORD/OP/NL tokens.

    Conservative choices mirror the bash tokenizer: '#' starts a comment at
    the beginning of a word, quoted text is literal (quoted=True), $(...)
    substitutions are recorded as executed, here-strings (@"..."@ / @'...'@)
    become quoted words, a trailing backtick joins lines.
    """
    tokens = []
    i = 0
    n = len(text)
    parts, quoted, subs = [], False, []
    word_start = True

    def flush():
        nonlocal parts, quoted, subs
        if parts or quoted or subs:
            tokens.append(Word("".join(parts), quoted, subs))
        parts, quoted, subs = [], False, []

    while i < n:
        c = text[i]
        if c == "\n":
            flush()
            tokens.append((NL,))
            word_start = True
            i += 1
            continue
        if c in " \t\r\f\v":
            flush()
            word_start = True
            i += 1
            continue
        if c == "#" and word_start:
            j = text.find("\n", i)
            i = n if j == -1 else j
            continue
        if c == "`":
            if i + 1 < n and text[i + 1] == "\n":
                i += 2
                word_start = False
                continue
            if i + 1 < n:
                parts.append(text[i + 1])
                i += 2
                continue
            parts.append(c)
            i += 1
            continue
        if c == "'" :
            # single-quoted string; '' inside is an escaped quote
            j = i + 1
            buf = []
            while j < n:
                if text[j] == "'":
                    if text[j + 1:j + 2] == "'":
                        buf.append("'")
                        j += 2
                        continue
                    break
                buf.append(text[j])
                j += 1
            parts.append("".join(buf))
            quoted = True
            i = j + 1 if j < n else n
            word_start = False
            continue
        if c == '"':
            content, sub_list, i = _read_double_quote(text, i, ps=True)
            parts.append(content)
            quoted = True
            subs.extend(sub_list)
            word_start = False
            continue
        if c == "@" and text[i + 1:i + 2] in ("'", '"') and word_start:
            quote = text[i + 1]
            closing = quote + "@"
            j = text.find("\n", i)
            i = n if j == -1 else j + 1
            body_lines = []
            found = False
            while i < n:
                j = text.find("\n", i)
                line = text[i:(n if j == -1 else j)]
                i = n if j == -1 else j + 1
                if line.lstrip().startswith(closing):
                    found = True
                    break
                body_lines.append(line)
            parts.append("\n".join(body_lines))
            quoted = True
            word_start = True
            continue
        if c == "$":
            j = i + 1
            if j < n and text[j] == "(":
                k = _find_paren_close(text, j + 1)
                subs.append(text[j + 2:k])
                i = k + 1
                word_start = False
                continue
            if j < n and text[j] == "{":
                k = text.find("}", j)
                j = n if k == -1 else k + 1
            elif j < n and text[j] == "$":
                j += 1
            else:
                while j < n and (text[j].isalnum() or text[j] == "_" or text[j] == ":"):
                    j += 1
            parts.append(text[i:j])
            i = j
            word_start = False
            continue
        if c in ";|&":
            flush()
            if text[i + 1:i + 2] == c:
                tokens.append((OP, c * 2))
                i += 2
            else:
                tokens.append((OP, c))
                i += 1
            word_start = True
            continue
        if c in "(),>":
            flush()
            if c == ">" and text[i + 1:i + 2] == ">":
                tokens.append((OP, ">>"))
                i += 2
            else:
                tokens.append((OP, c))
                i += 1
            word_start = True
            continue
        parts.append(c)
        i += 1
        word_start = False
    flush()
    return tokens


def tokenize(command, dialect):
    if dialect == "powershell":
        return tokenize_powershell(command)
    return tokenize_bash(command)


# --------------------------------------------------------------------------
# analysis
# --------------------------------------------------------------------------

def split_segments(tokens):
    """Split a token list into simple-command segments (word lists).
    Segments are separated by newlines and by ; | || && &. Other operators
    (parentheses, redirections, commas) are ignored for our purposes."""
    segments = [[]]
    for token in tokens:
        if isinstance(token, Word):
            segments[-1].append(token)
            continue
        kind, value = token
        if kind == NL or (kind == OP and value in SEGMENT_BREAK_OPS):
            if segments[-1]:
                segments.append([])
    return [segment for segment in segments if segment]


def resolve_executable(words):
    """Return (index, lowercase-executable-name) of the command a simple
    command really runs, skipping wrappers, variable assignments and flags.
    Returns (None, None) when the segment does not run an executable."""
    i = 0
    n = len(words)
    while i < n:
        text = words[i].text
        low = text.lower()
        if text.startswith("$"):
            i += 1
            continue
        if low in PREFIX_WRAPPERS:
            i += 1
            if low in ("sudo", "doas"):
                while i < n:
                    flag = words[i].text
                    if (flag in SUDO_VALUE_FLAGS
                            or flag.startswith(SUDO_VALUE_PREFIXES)):
                        i += 2
                    elif flag.startswith("-") and ("=" in flag or flag.startswith("--")):
                        i += 1
                    else:
                        break
            elif low == "env":
                while i < n and (ASSIGN_RE.match(words[i].text)
                                 or words[i].text.startswith("-")):
                    i += 1
            continue
        if ASSIGN_RE.match(text):
            i += 1
            continue
        if text.startswith("-"):
            i += 1
            continue
        return i, low
    return None, None


def base_name(path):
    """Executable name from a possible path, on any platform."""
    name = path.replace("\\", "/").rsplit("/", 1)[-1]
    if platform.system() == "Windows" or name.lower().endswith(".exe"):
        name = re.sub(r"\.(exe|cmd|bat|com|ps1)$", "", name, flags=re.IGNORECASE)
    return name.lower()


def rm_has_recursive_and_force(flag_words):
    """True when rm is called with both a recursive and a force flag."""
    recursive = force = False
    for word in flag_words:
        if word.text == "--":
            break
        text = word.text
        if not text.startswith("-") or text == "-":
            continue
        if text == "--recursive":
            recursive = True
        elif text == "--force":
            force = True
        elif text.startswith("--"):
            continue
        else:
            body = text[1:]
            if "r" in body or "R" in body:
                recursive = True
            if "f" in body:
                force = True
    return recursive and force


GIT_OPTS_WITH_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace",
                       "--exec-path", "--super-prefix", "--info-path"}


def git_force_push(words, exe_index):
    """True for `git push` with --force or -f (including short clusters
    such as -uf). `--force-with-lease` is allowed on purpose. Global git
    options (git -C dir, git --no-pager, ...) are skipped."""
    after = words[exe_index + 1:]
    push_index = None
    i = 0
    n = len(after)
    while i < n:
        text = after[i].text
        if text == "push":
            push_index = i
            break
        if text.startswith("-"):
            if "=" in text or text not in GIT_OPTS_WITH_VALUE:
                i += 1
            else:
                i += 2
            continue
        if ASSIGN_RE.match(text):
            i += 1
            continue
        break
    if push_index is None:
        return False
    for word in after[push_index + 1:]:
        text = word.text
        if text == "--force":
            return True
        if text.startswith("--"):
            continue
        if text.startswith("-") and text != "-" and "f" in text[1:]:
            return True
    return False


DROP_TABLE_RE = re.compile(r"\bdrop\s+(?:temporary\s+|temp\s+)?table\b", re.IGNORECASE)
TRUNCATE_RE = re.compile(r"\btruncate\b", re.IGNORECASE)
DELETE_FROM_RE = re.compile(r"\bdelete\s+from\b", re.IGNORECASE)
WHERE_RE = re.compile(r"\bwhere\b", re.IGNORECASE)

# Executables that are themselves a bare SQL statement typed into the shell.
BARE_SQL_EXES = {"drop", "truncate", "delete"}


def _sql_reasons_in_text(text):
    """Check one chunk of SQL text (quotes already removed)."""
    reasons = []
    if DROP_TABLE_RE.search(text):
        reasons.append("sql_drop_table")
    if TRUNCATE_RE.search(text):
        reasons.append("sql_truncate")
    for statement in text.split(";"):
        if DELETE_FROM_RE.search(statement) and not WHERE_RE.search(statement):
            reasons.append("sql_delete_without_where")
            break
    return reasons


def sql_reasons(words):
    """Scan the words of a DB-client command for destructive SQL.
    Each word is checked on its own (a quoted -c argument usually holds one
    or more complete statements) and the whole command is checked as well
    (unquoted SQL spread over several words)."""
    found = set()
    for word in words:
        found.update(_sql_reasons_in_text(word.text))
    joined = " ".join(word.text for word in words)
    found.update(_sql_reasons_in_text(joined))
    return sorted(found)


def ps_recurse_and_force(flag_words):
    """True for Remove-Item (or an alias) called with both -Recurse and
    -Force. PowerShell allows unambiguous abbreviations (-rec, -fo), and we
    also accept the bash-style -rf/-fr clusters defensively."""
    recurse = force = False
    for word in flag_words:
        text = word.text
        if not text.startswith("-") or text == "-" or text.startswith("--"):
            continue
        name = text[1:].lower()
        if not name:
            continue
        if name in ("rf", "fr"):
            recurse = force = True
            continue
        if "recurse".startswith(name):
            recurse = True
        if "force".startswith(name):
            force = True
    return recurse and force


def shell_c_operand(words):
    """For `sh -c "..."` / `pwsh -Command "..."`: return the operand words
    that must be analysed recursively."""
    for index, word in enumerate(words):
        text = word.text.lower()
        if text in ("-c", "-command") or (
                text.startswith("-") and not text.startswith("--")
                and ("c" in text[1:] or "command" in text[1:].lower())):
            return words[index + 1:]
    return []


def analyze_words(words, dialect, depth=0):
    """Analyse the words of one simple-command segment. Returns a list of
    reason codes."""
    if depth > 4:
        return []
    reasons = []

    # Command substitutions always execute, wherever they appear.
    for word in words:
        for sub in word.subs:
            for token_list in split_segments(tokenize(sub, dialect)):
                for reason in analyze_words(token_list, dialect, depth + 1):
                    if reason not in reasons:
                        reasons.append(reason)

    exe_index, exe = resolve_executable(words)
    if exe is None:
        return reasons
    exe_name = base_name(exe)
    rest = words[exe_index + 1:]

    if dialect == "powershell":
        if exe_name in PS_REMOVE_ITEMS:
            if ps_recurse_and_force(rest):
                reasons.append("ps_remove_item_recursive_force")
        elif exe_name == "git":
            if git_force_push(words, exe_index):
                reasons.append("git_force_push")
        elif exe_name in DB_CLIENTS:
            reasons.extend(sql_reasons(words))
        elif exe_name.lower() in BARE_SQL_EXES:
            stmt = " ".join([exe_name] + [w.text for w in rest])
            reasons.extend(_sql_reasons_in_text(stmt))
        elif exe_name in PS_SHELLS:
            for word in shell_c_operand(rest):
                for token_list in split_segments(tokenize(word.text, dialect)):
                    for reason in analyze_words(token_list, dialect, depth + 1):
                        if reason not in reasons:
                            reasons.append(reason)
        elif exe_name in ("invoke-expression", "iex"):
            for word in rest[:1]:
                for token_list in split_segments(tokenize(word.text, dialect)):
                    for reason in analyze_words(token_list, dialect, depth + 1):
                        if reason not in reasons:
                            reasons.append(reason)
    else:
        if exe_name == "rm":
            if rm_has_recursive_and_force(rest):
                reasons.append("rm_recursive_force")
        elif exe_name == "git":
            if git_force_push(words, exe_index):
                reasons.append("git_force_push")
        elif exe_name in DB_CLIENTS:
            reasons.extend(sql_reasons(words))
        elif exe_name.lower() in BARE_SQL_EXES:
            stmt = " ".join([exe_name] + [w.text for w in rest])
            reasons.extend(_sql_reasons_in_text(stmt))
        elif exe_name in BASH_SHELLS:
            for word in shell_c_operand(rest):
                for token_list in split_segments(tokenize(word.text, dialect)):
                    for reason in analyze_words(token_list, dialect, depth + 1):
                        if reason not in reasons:
                            reasons.append(reason)
        elif exe_name == "eval":
            for word in rest[:1]:
                for token_list in split_segments(tokenize(word.text, dialect)):
                    for reason in analyze_words(token_list, dialect, depth + 1):
                        if reason not in reasons:
                            reasons.append(reason)
        elif exe_name == "xargs":
            if rest:
                for reason in analyze_words(rest, dialect, depth + 1):
                    if reason not in reasons:
                        reasons.append(reason)

    # Container/remote wrappers: `docker exec <c> ...`, `kubectl exec <c> -- ...`
    if exe_name in ("docker", "podman", "kubectl", "helm"):
        inner = []
        seen_exec = False
        skip_container = True
        for word in rest:
            if not seen_exec:
                if word.text == "exec":
                    seen_exec = True
                continue
            if skip_container:
                # the first bare word after `exec` is the container/pod name
                skip_container = False
                continue
            # everything else (including flags and "--") belongs to the
            # inner command and is analysed by resolve_executable below
            inner.append(word)
        if seen_exec and inner:
            for reason in analyze_words(inner, dialect, depth + 1):
                if reason not in reasons:
                    reasons.append(reason)

    return reasons


def analyze_command(command, dialect):
    """Analyse a whole command string. Returns a list of reason codes."""
    reasons = []
    for segment in split_segments(tokenize(command, dialect)):
        for reason in analyze_words(segment, dialect):
            if reason not in reasons:
                reasons.append(reason)
    return reasons


# --------------------------------------------------------------------------
# reasons, messages and logging
# --------------------------------------------------------------------------

REASON_INFO = {
    "rm_recursive_force": (
        'rm with recursive and force flags (the "rm -rf" pattern)',
        "Review what you are about to delete first (ls, or rm -r without -f), "
        "or run the deletion yourself in your own terminal.",
    ),
    "ps_remove_item_recursive_force": (
        "Remove-Item -Recurse -Force deletes a whole tree with no confirmation",
        "Review the path first, or drop -Force to be prompted for confirmation.",
    ),
    "git_force_push": (
        "git push --force / -f overwrites the remote history",
        "Use git push --force-with-lease instead, or push to a new branch.",
    ),
    "sql_drop_table": (
        "DROP TABLE destroys an entire table",
        "Double-check the table name; prefer a backup or a migration first.",
    ),
    "sql_truncate": (
        "TRUNCATE empties an entire table",
        "Double-check the table; consider DELETE with a WHERE clause, "
        "or take a backup first.",
    ),
    "sql_delete_without_where": (
        "DELETE FROM without a WHERE clause deletes every row of the table",
        "Add a WHERE clause to limit the rows, or wrap it in a transaction "
        "you can roll back.",
    ),
}


def build_block_message(reasons, command, tool_name, dialect):
    lines = [
        "[block-destructive] BLOCKED by the PreToolUse hook "
        "(destructive-command guard).",
        "",
        "Reasons:",
    ]
    for number, reason in enumerate(reasons, 1):
        title, hint = REASON_INFO.get(
            reason, (reason.replace("_", " "), "Review the command."))
        lines.append("  %d. %s" % (number, title))
        lines.append("     Hint: %s" % hint)
    lines.append("")
    lines.append("Command (%s): %s" % (tool_name or dialect, command))
    lines.append("")
    lines.append(
        "The command was NOT executed. If this is really what you want to do, "
        "run it yourself in your own terminal outside Claude Code; "
        "otherwise adjust the command (see the hints above) and retry."
    )
    return "\n".join(lines)


def log_path():
    override = os.environ.get(LOG_ENV)
    if override:
        return Path(override).expanduser()
    return DEFAULT_LOG_PATH


def log_block(reasons, command, tool_name, cwd, session_id, dialect):
    """Append one structured JSON line to the blocked-command log.
    Never raises: a logging problem must not break the hook."""
    entry = {
        "timestamp": datetime.now().astimezone().isoformat(timespec="seconds"),
        "hook": HOOK_NAME,
        "tool": tool_name,
        "shell": dialect,
        "cwd": cwd,
        "session_id": session_id,
        "command": command,
        "reasons": reasons,
    }
    try:
        path = log_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except OSError:
        sys.stderr.write(
            "[%s] WARNING: could not write to the blocked-command log (%s)\n"
            % (HOOK_NAME, log_path())
        )


# --------------------------------------------------------------------------
# hook entry point
# --------------------------------------------------------------------------

def deny_json(reason):
    return json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }
    }, ensure_ascii=False)


def run_hook(stdin_text, output_mode):
    """Process one hook event. Returns the process exit code."""
    if os.environ.get(DISABLE_ENV, "").strip().lower() in ("1", "true", "yes", "on"):
        return 0  # escape hatch
    try:
        event = json.loads(stdin_text)
    except (ValueError, TypeError):
        # Fail closed, like the official hook examples: an unreadable input
        # is an anomaly, not a normal command.
        message = ("[%s] BLOCKED: the hook could not read its input "
                   "(stdin was not valid JSON)." % HOOK_NAME)
        if output_mode == "json":
            print(deny_json("Hook could not read its input"))
            return 0
        sys.stderr.write(message + "\n")
        return 2
    if not isinstance(event, dict):
        sys.stderr.write("[%s] BLOCKED: hook input is not a JSON object.\n" % HOOK_NAME)
        return 2
    if event.get("hook_event_name", "PreToolUse") != "PreToolUse":
        return 0
    tool_name = event.get("tool_name") or ""
    if tool_name.lower() == "powershell":
        dialect = "powershell"
    elif tool_name.lower() == "bash":
        dialect = "bash"
    else:
        return 0  # not a shell tool: nothing to do
    tool_input = event.get("tool_input") or {}
    command = tool_input.get("command") if isinstance(tool_input, dict) else None
    if not isinstance(command, str) or not command.strip():
        return 0  # nothing to analyse
    try:
        reasons = analyze_command(command, dialect)
    except Exception as error:  # noqa: BLE001 - a hook bug must not block work
        sys.stderr.write(
            "[%s] internal error while analysing the command (%s: %s); "
            "allowing the call to proceed.\n" % (HOOK_NAME, type(error).__name__, error)
        )
        return 0
    if not reasons:
        return 0
    message = build_block_message(reasons, command, tool_name, dialect)
    log_block(reasons, command, tool_name, event.get("cwd"),
              event.get("session_id"), dialect)
    if output_mode == "json":
        print(deny_json(message))
        return 0
    sys.stderr.write(message + "\n")
    return 2


# --------------------------------------------------------------------------
# --check mode
# --------------------------------------------------------------------------

def run_check(command, dialect):
    reasons = analyze_command(command, dialect)
    if not reasons:
        print("ALLOW: %s" % command)
        return 0
    print(build_block_message(reasons, command,
                              "PowerShell" if dialect == "powershell" else "Bash",
                              dialect))
    return 2


# --------------------------------------------------------------------------
# --install mode
# --------------------------------------------------------------------------

def hook_command_string(script_path):
    """The value for the hook `command` field that runs this script."""
    if os.name == "nt":
        return '"%s" "%s"' % (sys.executable, script_path)
    return shlex.join([sys.executable, str(script_path)])


def install(settings_path, script_path):
    settings_path = Path(settings_path).expanduser()
    script_path = Path(script_path).expanduser()
    if not script_path.is_file():
        sys.stderr.write(
            "[%s] ERROR: hook script not found at %s\n"
            "       Copy block_destructive.py there first (see README.md), "
            "then run --install again.\n" % (HOOK_NAME, script_path)
        )
        return 1
    data = {}
    if settings_path.exists():
        try:
            data = json.loads(settings_path.read_text(encoding="utf-8"))
        except ValueError as error:
            sys.stderr.write(
                "[%s] ERROR: %s is not valid JSON (%s). Fix it, then run "
                "--install again.\n" % (HOOK_NAME, settings_path, error)
            )
            return 1
        if not isinstance(data, dict):
            sys.stderr.write("[%s] ERROR: %s must contain a JSON object.\n"
                             % (HOOK_NAME, settings_path))
            return 1
    hooks = data.setdefault("hooks", {})
    if not isinstance(hooks, dict):
        sys.stderr.write("[%s] ERROR: %s has a non-object 'hooks' value.\n"
                         % (HOOK_NAME, settings_path))
        return 1
    pre_tool_use = hooks.setdefault("PreToolUse", [])
    if not isinstance(pre_tool_use, list):
        sys.stderr.write("[%s] ERROR: PreToolUse must be a list.\n" % HOOK_NAME)
        return 1
    marker = str(script_path)

    def entry_already_installed(entry):
        if not isinstance(entry, dict):
            return False
        for handler in entry.get("hooks", []) or []:
            if not isinstance(handler, dict):
                continue
            command = handler.get("command")
            if isinstance(command, str) and marker in command:
                return True
            for arg in handler.get("args", []) or []:
                if isinstance(arg, str) and marker in arg:
                    return True
        return False

    for entry in pre_tool_use:
        if entry_already_installed(entry):
            print("[%s] already installed in %s" % (HOOK_NAME, settings_path))
            return 0
    command = hook_command_string(script_path)
    pre_tool_use.append({
        "matcher": "Bash|PowerShell",
        "hooks": [
            {"type": "command", "command": command},
        ],
    })
    if settings_path.exists():
        shutil.copy2(settings_path, settings_path.with_suffix(settings_path.suffix + ".bak"))
    settings_path.parent.mkdir(parents=True, exist_ok=True)
    settings_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    print("[%s] installed hook in %s" % (HOOK_NAME, settings_path))
    print("      matcher: Bash|PowerShell")
    print("      command: %s" % command)
    print("      log:     %s" % log_path())
    print("Claude Code picks up settings changes automatically; restart it "
          "if the hook does not fire.")
    return 0


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="block_destructive.py",
        description="Claude Code PreToolUse hook that blocks destructive "
                    "shell commands (rm -rf, git push --force, DROP TABLE, "
                    "TRUNCATE, DELETE FROM without WHERE).",
    )
    parser.add_argument("--check", metavar="COMMAND",
                        help="analyse COMMAND instead of reading a hook event "
                             "from stdin; exits 2 when blocked, 0 when allowed")
    parser.add_argument("--shell", choices=("bash", "powershell"), default="bash",
                        help="shell dialect for --check (default: bash)")
    parser.add_argument("--install", action="store_true",
                        help="register the hook in the Claude Code settings "
                             "file (idempotent)")
    parser.add_argument("--settings", metavar="PATH",
                        help="settings file for --install "
                             "(default: ~/.claude/settings.json)")
    parser.add_argument("--script-path", metavar="PATH",
                        help="path of the installed hook script for --install "
                             "(default: ~/.claude/hooks/block_destructive.py)")
    parser.add_argument("--output", choices=("stderr", "json"), default="stderr",
                        help="hook output mode: exit 2 + stderr message "
                             "(default), or exit 0 + permissionDecision JSON")
    args = parser.parse_args(argv)

    if args.check is not None:
        return run_check(args.check, args.shell)
    if args.install:
        return install(args.settings or DEFAULT_SETTINGS_PATH,
                       args.script_path or DEFAULT_HOOK_SCRIPT)
    stdin_text = sys.stdin.read()
    return run_hook(stdin_text, args.output)


if __name__ == "__main__":
    sys.exit(main())
