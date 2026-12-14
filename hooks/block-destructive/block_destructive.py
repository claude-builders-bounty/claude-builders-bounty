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
  * the event JSON arrives on stdin (read as UTF-8, always):
    {"session_id": ..., "cwd": ..., "hook_event_name": "PreToolUse",
     "tool_name": "Bash", "tool_input": {"command": "..."}}
  * exit 0 -> no decision, the normal permission flow applies
  * exit 2 -> the tool call is blocked, the stderr message is fed back
              to Claude

Failure policy (deliberate, documented in README.md too):
  * an unexpected internal error while analysing a command FAILS OPEN:
    the call is allowed (a hook bug must not break everyday work), but it
    is reported on stderr AND appended to the log as an "internal_error"
    event so it is never silent. The tokenizer/parser are regression-tested
    against newline-containing commands precisely so this path stays rare.
  * unreadable hook input (invalid JSON, non-object JSON) FAILS CLOSED
    (exit 2) and the protocol error is logged (without the raw stdin).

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
  CLAUDE_PROJECT_DIR          project directory reported in the log as
                              "project_path" (set by Claude Code); the
                              event "cwd" is used as fallback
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

# Shell control keywords that never name an executable: a segment may start
# with one of these and still run a real command later
# (`if rm -rf /; then ...`, PowerShell `if ($x) { Remove-Item ... -Force }`).
CONTROL_WORDS = {
    "if", "then", "else", "elseif", "elif", "fi", "while", "until", "do",
    "done", "for", "in", "case", "esac", "function", "select",
    # PowerShell keywords / script-block structure
    "switch", "data", "begin", "process", "end", "param", "model",
    "workflow", "class", "throw", "return", "exit", "trap", "finally",
    "catch", "try", "foreach", "default",
}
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
        if c in "(){}" and (c in "()" or word_start):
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
        if c in "(){},>":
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

# PowerShell script blocks that ARE invoked with their block argument: a
# `{ ... }` after one of these cmdlets/aliases runs, so its words are
# analysed as commands. `Write-Output { ... }` / `$x = { ... }` blocks are
# data and must NOT be analysed (re-review R4 false positives).
PS_BLOCK_INVOKERS = {"where-object", "foreach-object", "where",
                     "group-object", "?", "%"}

# Tokens after which a `{` opens a command-position script block
# (if/foreach/switch bodies, `& { ... }`, pipelines, line starts).
PS_BLOCK_OPEN_OPS = {")", "{", "&", "|", "||", "&&", ";"}


def _ps_brace_command_position(prev):
    """True when a `{` token right after `prev` opens a script block that
    PowerShell will execute (control keyword or invoking cmdlet before it,
    after `)`, after `&`/pipeline operators, or at a line start)."""
    if prev is None:
        return False
    if isinstance(prev, Word):
        low = prev.text.lower()
        return low in CONTROL_WORDS or low in PS_BLOCK_INVOKERS
    if not isinstance(prev, tuple) or not prev:
        return False
    kind = prev[0]
    value = prev[1] if len(prev) > 1 else None
    if kind == NL:
        return True
    return kind == OP and value in PS_BLOCK_OPEN_OPS


def split_segments(tokens, split_braces=False):
    """Split a token list into simple-command segments (word lists).
    Segments are separated by newlines and by ; | || && &. Other operators
    (parentheses, redirections, commas) are ignored for our purposes.
    With split_braces=True (PowerShell), a `{` that opens a command-position
    script block (after if/foreach/switch, after `&`, ...) also separates,
    and the matching `}` closes it; the words inside are analysed as
    commands. Braces that are argument values (`Write-Output { ... }`,
    `$x = { ... }`) or expression contents (`Remove-Item -Path ({ "demo"
    }.Invoke()) -Recurse -Force`) do NOT separate: their words are data
    (re-review R4), while the flags of the command around an expression
    stay with it."""
    segments = [[]]
    brace_depth = 0
    skip_depth = 0  # > 0 while inside a non-command { ... } data block
    prev = None
    for token in tokens:
        if isinstance(token, Word):
            if skip_depth == 0:
                segments[-1].append(token)
            prev = token
            continue
        # Newline tokens are one-element tuples ((NL,)); operator tokens
        # are (OP, value). Never unpack blindly: a malformed or unexpected
        # token must not crash the hook (C1 regression: "rm -rf x\n" used
        # to raise ValueError here and fail open silently).
        if not isinstance(token, tuple) or not token:
            continue
        kind = token[0]
        value = token[1] if len(token) > 1 else None
        if split_braces and kind == OP and value == "{":
            if _ps_brace_command_position(prev):
                brace_depth += 1
                if segments[-1]:
                    segments.append([])
            else:
                skip_depth += 1
            prev = token
            continue
        if split_braces and kind == OP and value == "}":
            if skip_depth > 0:
                skip_depth -= 1
            elif brace_depth > 0:
                brace_depth -= 1
                if segments[-1]:
                    segments.append([])
            # a `}` that closes nothing is ordinary expression text: no
            # separation, its surrounding words stay in one segment
            prev = token
            continue
        if kind == NL or (kind == OP and value in SEGMENT_BREAK_OPS):
            if segments[-1]:
                segments.append([])
        prev = token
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
        if low in ("for", "select"):
            # `for VAR in LIST; do CMD; done` / `select N in LIST; do ...`:
            # the loop variable and the list words are data, never the
            # executable (re-review R4: `for rm in -rf; do ...` used to
            # report the loop variable as the command).
            i += 1
            if i < n:
                i += 1  # the loop variable name
            while i < n and words[i].text.lower() != "in":
                i += 1
            if i >= n:
                return None, None
            i += 1  # past `in`
            while i < n and words[i].text.lower() != "do":
                i += 1
            if i >= n:
                return None, None  # no `do` body in this segment
            continue
        if low in CONTROL_WORDS:
            i += 1
            continue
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
            # "-" ends the option list (everything after is a path:
            # `rm -rf -- -r` must not read flags from the path).
            if "-" in body:
                body = body.split("-", 1)[0]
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
    # Options of `git push` that consume a value. Per the git CLI syntax
    # (https://git-scm.com/docs/gitcli) the attached form `-oVALUE` takes
    # the whole rest of the word as its value - dashes included, so
    # `-o-ci` and `-o-foo` are values and the flags after them are still
    # seen (re-review R3: the value used to be truncated at the first
    # internal dash, which made the following --force/-f disappear).
    # `-P` is NOT a git push option and gets no special treatment.
    i = push_index + 1
    n_after = len(after)
    while i < n_after:
        text = after[i].text
        if text in ("-o", "--push-option", "--receive-pack"):
            i += 2  # the option consumes the next word as its value
            continue
        if text == "--force":
            return True
        if text.startswith("--"):
            i += 1
            continue
        if text.startswith("-") and text != "-":
            body = text[1:]
            j = 0
            while j < len(body):
                ch = body[j]
                if ch == "o":
                    if j == len(body) - 1:
                        i += 1  # trailing -o: the next word is its value
                    # otherwise the rest of the word is the attached value
                    break
                if ch == "f":
                    return True
                j += 1
            i += 1
            continue
        i += 1
    return False


DROP_TABLE_RE = re.compile(r"\bdrop\s+(?:temporary\s+|temp\s+)?table\b", re.IGNORECASE)
TRUNCATE_RE = re.compile(r"\btruncate\b", re.IGNORECASE)
DELETE_FROM_RE = re.compile(r"\bdelete\s+from\b", re.IGNORECASE)
WHERE_RE = re.compile(r"\bwhere\b", re.IGNORECASE)

# Executables that are themselves a bare SQL statement typed into the shell.
BARE_SQL_EXES = {"drop", "delete"}  # `truncate` has its own coreutils-aware branch


DOLLAR_TAG_RE = re.compile(r"\$(?:[A-Za-z_][A-Za-z0-9_]*)?\$")


def _sql_clean(text, hash_comment=True, dollar_quote=False):
    """Remove SQL string literals, quoted identifiers and comments from a
    chunk of SQL text, so that dangerous-looking text inside them is not
    executed SQL and, conversely, a WHERE hidden in a comment does not
    count as a real WHERE clause.

      '...' (with '' escapes) and "..."   -> neutral placeholder
      -- ... and /* ... */                -> comments removed
      # ...                               -> line comment only when
                                             hash_comment (MySQL family);
                                             in PostgreSQL `#` is XOR
      $tag$ ... $tag$                     -> string when dollar_quote
                                             (PostgreSQL dollar quoting)
    """
    out = []
    i = 0
    n = len(text)
    while i < n:
        c = text[i]
        if c == "'":
            j = i + 1
            while j < n:
                if text[j] == "'":
                    if text[j + 1:j + 2] == "'":
                        j += 2
                        continue
                    break
                j += 1
            out.append(" '' ")
            i = j + 1 if j < n else n
            continue
        if c == '"':
            j = text.find('"', i + 1)
            j = n if j == -1 else j
            out.append(' "" ')
            i = j + 1
            continue
        if dollar_quote and c == "$":
            match = DOLLAR_TAG_RE.match(text, i)
            if match:
                tag = match.group(0)
                end = text.find(tag, i + len(tag))
                if end != -1:
                    out.append(" '' ")
                    i = end + len(tag)
                    continue
        if text[i:i + 2] in ("--", "/*"):
            if text[i:i + 2] == "--":
                j = text.find("\n", i)
            else:
                j = text.find("*/", i + 2)
                j = n if j == -1 else j + 2
            i = n if j == -1 else j
            out.append(" ")
            continue
        if c == "#" and hash_comment:
            j = text.find("\n", i)
            i = n if j == -1 else j
            out.append(" ")
            continue
        out.append(c)
        i += 1
    return "".join(out)


MYSQL_FAMILY = {"mysql", "mysqlsh", "mariadb"}
POSTGRES_FAMILY = {"psql"}


def _sql_client_flags(exe_name):
    """(hash_comment, dollar_quote) for the SQL dialect of a client:
    `#` is a line comment in the MySQL family but the XOR operator in
    PostgreSQL; dollar quoting ($tag$...$tag$) is PostgreSQL-only
    (re-review R2)."""
    low = (exe_name or "").lower()
    hash_comment = low in MYSQL_FAMILY
    dollar_quote = low in POSTGRES_FAMILY
    return hash_comment, dollar_quote


def _has_truncate_statement(text):
    """True for a TRUNCATE statement, not the MySQL numeric function
    TRUNCATE(x, d) (re-review MEDIUM: `SELECT TRUNCATE(12.345,2)` is a
    SELECT, not a truncation)."""
    for match in TRUNCATE_RE.finditer(text):
        rest = text[match.end():].lstrip()
        if rest.startswith("("):
            continue
        return True
    return False


def _delete_has_where_at_same_depth(statement):
    """True when every `DELETE FROM` of the statement has a WHERE clause at
    the same parenthesis depth after it. A WHERE inside a subquery or CTE
    belongs to that subquery, not to the DELETE (re-review R2:
    `WITH q AS (SELECT id FROM a WHERE active) DELETE FROM demo` deletes
    every row, and `DELETE FROM t RETURNING (SELECT 1 WHERE true)` too)."""
    depths = []
    depth = 0
    for char in statement:
        depths.append(depth)
        if char == "(":
            depth += 1
        elif char == ")":
            depth = max(0, depth - 1)
    deletes = [match.start() for match in DELETE_FROM_RE.finditer(statement)]
    if not deletes:
        return True
    wheres = [(match.start(), depths[match.start()])
              for match in WHERE_RE.finditer(statement)]
    for position in deletes:
        at_depth = depths[position]
        if not any(where_pos > position and where_depth == at_depth
                   for where_pos, where_depth in wheres):
            return False
    return True


def _sql_reasons_in_text(text, exe_name=None):
    """Check one chunk of SQL text. Comments and quoted literals are
    stripped first: `DELETE FROM t -- WHERE id=1` has no real WHERE, and
    `DELETE FROM t WHERE note = 'drop table x'` really has one."""
    hash_comment, dollar_quote = _sql_client_flags(exe_name)
    text = _sql_clean(text, hash_comment=hash_comment,
                      dollar_quote=dollar_quote)
    reasons = []
    if DROP_TABLE_RE.search(text):
        reasons.append("sql_drop_table")
    if _has_truncate_statement(text):
        reasons.append("sql_truncate")
    for statement in text.split(";"):
        if DELETE_FROM_RE.search(statement) \
                and not _delete_has_where_at_same_depth(statement):
            reasons.append("sql_delete_without_where")
            break
    return reasons


# Options that carry the SQL itself: their value is SQL even when it
# starts with a dash (re-review R2: `psql -c '-- migration\nDROP TABLE x'`
# used to be discarded because the argument began with `-`).
SQL_QUERY_OPTS = {"-c", "-e", "-C", "--query", "--execute"}
# Connection options whose value is NOT SQL (a database name, a host, ...):
# the word after them is dropped (re-review MEDIUM: `psql -d truncate`
# named a database "truncate").
SQL_VALUE_OPTS = {"-d", "-D", "-h", "-p", "-P", "-U", "-u", "-n",
                  "--host", "--port", "--user", "--database", "--dbname"}


def _sql_payload_words(words, exe_name=None):
    """The words of a DB-client command that can carry SQL: operands,
    `--opt=value` attachments and the values of the SQL-carrying query
    options. Plain option words (`--server`, ...) are dropped so that a
    client flag cannot be mistaken for SQL; the values of connection
    options are dropped too."""
    payload = []
    expect_sql_value = False
    skip_value = False
    for word in words:
        text = word.text
        if expect_sql_value:
            expect_sql_value = False
            skip_value = False
            payload.append(text)
            continue
        if skip_value:
            skip_value = False
            continue
        if text in SQL_QUERY_OPTS:
            expect_sql_value = True
            continue
        if text in SQL_VALUE_OPTS:
            skip_value = True
            continue
        if text.startswith("-") and text != "-":
            attached_connection_value = any(
                opt.startswith("--") and text.startswith(opt + "=")
                for opt in SQL_VALUE_OPTS)
            if attached_connection_value:
                continue  # e.g. --host=truncate: a connection value
            for opt in SQL_QUERY_OPTS:
                if opt.startswith("--"):
                    if text.startswith(opt + "="):
                        after = text.split("=", 1)[1]
                        if after.strip():
                            payload.append(after)
                        break
                elif len(text) > len(opt) and text.startswith(opt):
                    # attached query value, e.g. `-c' DROP TABLE demo'`
                    # tokenised as one word (re-review R2 sql19)
                    payload.append(text[len(opt):])
                    break
            else:
                if "=" in text:
                    after = text.split("=", 1)[1]
                    if after.strip():
                        payload.append(after)
            continue
        payload.append(text)
    return payload


def sql_reasons(words, exe_name=None):
    """Scan the words of a DB-client command for destructive SQL.
    SQL-carrying words are checked individually (a quoted -c argument
    usually holds one or more complete statements) and joined as well
    (unquoted SQL spread over several words)."""
    payload = _sql_payload_words(words, exe_name)
    found = set()
    for word in payload:
        found.update(_sql_reasons_in_text(word, exe_name))
    joined = " ".join(payload)
    found.update(_sql_reasons_in_text(joined, exe_name))
    return sorted(found)


def ps_recurse_and_force(flag_words):
    """True for Remove-Item (or an alias) called with both -Recurse and
    -Force. PowerShell allows unambiguous abbreviations (-rec, -fo), the
    explicit boolean forms (-Recurse:$true / -Force:$true; $false does not
    count), and we also accept the bash-style -rf/-fr clusters defensively.
    A colon form with any other value (-Recurse:$var) is not assumed to
    switch the parameter on."""
    recurse = force = False
    for word in flag_words:
        text = word.text
        if not text.startswith("-") or text == "-" or text.startswith("--"):
            continue
        name = text[1:].lower()
        if not name:
            continue
        if ":" in name:
            param, _, value = name.partition(":")
            if value == "$true":
                if "recurse".startswith(param) and param:
                    recurse = True
                if "force".startswith(param) and param:
                    force = True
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
            for token_list in split_segments(tokenize(sub, dialect),
                                             split_braces=(dialect == "powershell")):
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
            reasons.extend(sql_reasons(words, exe_name))
        elif exe_name == "truncate":
            # coreutils `truncate` takes flags (-s, --help, ...); a bare
            # SQL TRUNCATE statement typed into the shell has none
            # (re-review MEDIUM: `truncate --help` used to be blocked).
            if not any(word.text.startswith("-") for word in rest):
                stmt = " ".join([exe_name] + [word.text for word in rest])
                reasons.extend(_sql_reasons_in_text(stmt))
        elif exe_name.lower() in BARE_SQL_EXES:
            stmt = " ".join([exe_name] + [w.text for w in rest])
            reasons.extend(_sql_reasons_in_text(stmt))
        elif exe_name in PS_SHELLS:
            for word in shell_c_operand(rest):
                for token_list in split_segments(tokenize(word.text, dialect),
                                                 split_braces=True):
                    for reason in analyze_words(token_list, dialect, depth + 1):
                        if reason not in reasons:
                            reasons.append(reason)
        elif exe_name in ("invoke-expression", "iex"):
            for word in rest[:1]:
                for token_list in split_segments(tokenize(word.text, dialect),
                                                 split_braces=True):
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
            reasons.extend(sql_reasons(words, exe_name))
        elif exe_name == "truncate":
            # coreutils `truncate` takes flags (-s, --help, ...); a bare
            # SQL TRUNCATE statement typed into the shell has none
            # (re-review MEDIUM: `truncate --help` used to be blocked).
            if not any(word.text.startswith("-") for word in rest):
                stmt = " ".join([exe_name] + [word.text for word in rest])
                reasons.extend(_sql_reasons_in_text(stmt))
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
    for segment in split_segments(tokenize(command, dialect),
                                  split_braces=(dialect == "powershell")):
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
        "Check what would be deleted first (e.g. ls). If the deletion is "
        "really intended, the user should run it in their own terminal; "
        "do not retry it through Claude Code.",
    ),
    "ps_remove_item_recursive_force": (
        "Remove-Item -Recurse -Force deletes a whole tree with no confirmation",
        "Check the path first. If the deletion is really intended, the user "
        "should run it in their own terminal; do not retry it through "
        "Claude Code.",
    ),
    "git_force_push": (
        "git push --force / -f overwrites the remote history",
        "Inspect what would be overwritten first (git log, git fetch and "
        "compare the refs) and ask the user to confirm; do not retry the "
        "force push through Claude Code.",
    ),
    "sql_drop_table": (
        "DROP TABLE destroys an entire table",
        "Double-check the table name; prefer a backup or a migration. If "
        "really intended, the user should run it in their own terminal.",
    ),
    "sql_truncate": (
        "TRUNCATE empties an entire table",
        "Double-check the table and take a backup first. If really "
        "intended, the user should run it in their own terminal.",
    ),
    "sql_delete_without_where": (
        "DELETE FROM without a WHERE clause deletes every row of the table",
        "Limit the rows with a WHERE clause (wrapped in a transaction you "
        "can roll back), or have the user run it in their own terminal; "
        "do not retry the unbounded DELETE through Claude Code.",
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
        "The command was NOT executed. Do not retry the destructive "
        "operation through Claude Code: if it is really what the user wants, "
        "the user should run it explicitly in their own terminal. Otherwise "
        "adjust to a safe, non-destructive command (see the hints above)."
    )
    return "\n".join(lines)


def log_path():
    override = os.environ.get(LOG_ENV)
    if override:
        return Path(override).expanduser()
    return DEFAULT_LOG_PATH


def project_path(cwd):
    """Project directory reported in the log: CLAUDE_PROJECT_DIR when
    Claude Code set it, the event cwd otherwise."""
    project_dir = (os.environ.get("CLAUDE_PROJECT_DIR") or "").strip()
    return project_dir or cwd


def _lock_log_file(fd):
    """Best-effort exclusive lock around one log append, so that concurrent
    hook processes cannot interleave or overwrite each other's line.
    A locking problem must never lose the log line: on failure we write
    anyway."""
    try:
        if os.name == "nt":
            import msvcrt
            os.lseek(fd, 0, os.SEEK_SET)
            try:
                msvcrt.locking(fd, msvcrt.LK_LOCK, 1)
            except OSError:
                pass
        else:
            import fcntl
            fcntl.flock(fd, fcntl.LOCK_EX)
    except Exception:  # noqa: BLE001 - locking is best effort
        pass


def _unlock_log_file(fd):
    try:
        if os.name == "nt":
            import msvcrt
            os.lseek(fd, 0, os.SEEK_SET)
            try:
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
            except OSError:
                pass
        else:
            import fcntl
            fcntl.flock(fd, fcntl.LOCK_UN)
    except Exception:  # noqa: BLE001
        pass


def log_event(entry):
    """Append one structured JSON line to the log. Never raises: a logging
    problem must not break the hook.

    The log holds full commands, which can be sensitive, so on POSIX the
    file is created with mode 0600 (owner read/write only; an existing
    file keeps its permissions). The whole line is written in a single
    os.write under an advisory lock, which keeps concurrent hook processes
    from losing or interleaving entries.
    """
    try:
        path = log_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = (json.dumps(entry, ensure_ascii=False) + "\n").encode("utf-8")
        fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        try:
            _lock_log_file(fd)
            os.write(fd, payload)
        finally:
            _unlock_log_file(fd)
            os.close(fd)
    except OSError:
        sys.stderr.write(
            "[%s] WARNING: could not write to the blocked-command log (%s)\n"
            % (HOOK_NAME, log_path())
        )
    except Exception:  # noqa: BLE001 - logging must never break the hook
        pass


def _base_event(tool_name, cwd, session_id, dialect, command):
    return {
        "timestamp": datetime.now().astimezone().isoformat(timespec="seconds"),
        "hook": HOOK_NAME,
        "tool": tool_name,
        "shell": dialect,
        "cwd": cwd,
        "project_path": project_path(cwd),
        "session_id": session_id,
        "command": command,
    }


def log_block(reasons, command, tool_name, cwd, session_id, dialect):
    """Append one structured JSON line describing a blocked command."""
    entry = _base_event(tool_name, cwd, session_id, dialect, command)
    entry["event"] = "blocked"
    entry["reasons"] = reasons
    log_event(entry)


def log_error_event(kind, detail, tool_name=None, cwd=None, session_id=None,
                    command=None, dialect=None):
    """Log a hook-side anomaly (internal parser error, protocol error).
    The raw stdin is never stored: only the error kind and a short detail.
    """
    entry = _base_event(tool_name, cwd, session_id, dialect, command)
    entry["event"] = kind
    entry["detail"] = detail[:500]
    log_event(entry)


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
        # is an anomaly, not a normal command. The protocol error is logged
        # (without storing the raw stdin).
        message = ("[%s] BLOCKED: the hook could not read its input "
                   "(stdin was not valid JSON)." % HOOK_NAME)
        log_error_event("protocol_error", "stdin was not valid JSON")
        if output_mode == "json":
            print(deny_json("Hook could not read its input"))
            return 0
        sys.stderr.write(message + "\n")
        return 2
    if not isinstance(event, dict):
        sys.stderr.write("[%s] BLOCKED: hook input is not a JSON object.\n" % HOOK_NAME)
        log_error_event("protocol_error",
                        "hook input is a %s, not a JSON object"
                        % type(event).__name__)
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
        # Fail open on purpose (see module docstring): the call proceeds,
        # but the anomaly is reported on stderr AND logged, so a parser
        # bug can never pass unnoticed.
        sys.stderr.write(
            "[%s] internal error while analysing the command (%s: %s); "
            "allowing the call to proceed (the error was logged).\n"
            % (HOOK_NAME, type(error).__name__, error)
        )
        log_error_event("internal_error",
                        "%s: %s" % (type(error).__name__, error),
                        tool_name=tool_name, cwd=event.get("cwd"),
                        session_id=event.get("session_id"),
                        command=command, dialect=dialect)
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
    try:
        reasons = analyze_command(command, dialect)
    except Exception as error:  # noqa: BLE001 - diagnostic tool: report, do not traceback
        sys.stderr.write("[%s] internal error while analysing the command "
                         "(%s: %s)\n" % (HOOK_NAME, type(error).__name__, error))
        return 1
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

def _norm_path(path):
    """Normalized, case-folded (on Windows) absolute path for comparisons."""
    return os.path.normcase(os.path.normpath(str(path)))


def _split_command_string(text):
    """Split a hook `command` string into argv-like words (quote aware)."""
    try:
        return shlex.split(text, posix=(os.name != "nt"))
    except ValueError:
        return text.split()


def _new_hook_handler(script_path):
    """The hook registration in exec form: interpreter and script path are
    separate argv words, so no shell ever re-parses (or eats the backslashes
    of) one combined command string - the Windows/Git Bash launch
    regression of re-review R1 (`command = sys.executable`,
    `args = [script]`, per https://code.claude.com/docs/en/hooks)."""
    return {"type": "command", "command": sys.executable,
            "args": [str(Path(script_path).resolve())]}


def _handler_runs_script(handler, script_path):
    """True when a hooks[] entry really runs this script synchronously:
    the exec form {command: <python>, args: [<script>]} or the legacy
    single-string form "<python> <script>". Paths are compared EXACTLY -
    no substring matching: a `block_destructive.py.bak` or an `echo`
    handler that merely mentions the path does not count (re-review R5).
    Async handlers (they cannot block a tool call) and handlers limited by
    an `if` condition do not count either."""
    if not isinstance(handler, dict):
        return False
    if handler.get("type", "command") != "command":
        return False
    if handler.get("async"):
        return False
    if handler.get("if"):
        return False
    script_target = _norm_path(script_path)
    command = handler.get("command")
    args = handler.get("args") or []
    if isinstance(command, str) and not args:
        words = _split_command_string(command)
        return (len(words) == 2
                and _norm_path(words[0]) == _norm_path(sys.executable)
                and _norm_path(words[1]) == script_target)
    if not isinstance(command, str) or not isinstance(args, list):
        return False
    if len(args) != 1 or not isinstance(args[0], str):
        return False
    return (_norm_path(command) == _norm_path(sys.executable)
            and _norm_path(args[0]) == script_target)


def install(settings_path, script_path):
    settings_path = Path(settings_path).expanduser()
    script_path = Path(script_path).expanduser().resolve()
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
    def covers_shell_tools(matcher):
        """True when the entry matcher covers both tools this hook guards:
        the exact "Bash|PowerShell" form (any order, extra matchers), a
        wildcard ("*", ".*"), an omitted matcher (which covers every tool)
        or an equivalent anchored regex such as "^(Bash|PowerShell)$"
        (re-review R5: these are all covered by the matcher semantics of
        https://code.claude.com/docs/en/hooks#matcher-patterns and must not
        be duplicated)."""
        if matcher is None:
            return True
        if not isinstance(matcher, str):
            return False
        pattern = matcher.strip()
        if not pattern:
            return True
        pattern = re.sub(r"^\(\?[A-Za-z]+\)", "", pattern)
        if pattern.startswith("^"):
            pattern = pattern[1:]
        if pattern.endswith("$"):
            pattern = pattern[:-1]
        outer = re.match(r"^\((.*)\)$", pattern, re.DOTALL)
        if outer:
            pattern = outer.group(1)
        parts = {part.strip().lower()
                 for part in pattern.split("|") if part.strip()}
        if not parts:
            return False
        if "*" in parts or ".*" in parts:
            return True
        return {"bash", "powershell"} <= parts

    def entry_status(entry):
        """(covers_shell_tools, has_exact_handler) for one PreToolUse entry."""
        if not isinstance(entry, dict):
            return False, False
        covers = covers_shell_tools(entry.get("matcher"))
        exact = any(_handler_runs_script(handler, script_path)
                    for handler in (entry.get("hooks") or []))
        return covers, exact

    for entry in pre_tool_use:
        covers, exact = entry_status(entry)
        if not (exact and covers):
            continue
        # The script is registered for both tools. A legacy single-string
        # registration is migrated in place to the exec form, because the
        # string form breaks when the hook is launched through Git Bash
        # (re-review R1); the exec form is left untouched.
        legacy = [handler for handler in (entry.get("hooks") or [])
                  if _handler_runs_script(handler, script_path)
                  and isinstance(handler.get("command"), str)
                  and not (handler.get("args") or [])]
        if legacy:
            for handler in legacy:
                handler.clear()
                handler.update(_new_hook_handler(script_path))
            if settings_path.exists():
                shutil.copy2(settings_path,
                             settings_path.with_suffix(
                                 settings_path.suffix + ".bak"))
            settings_path.write_text(json.dumps(data, indent=2) + "\n",
                                     encoding="utf-8")
            print("[%s] migrated the existing registration in %s to the "
                  "exec form (command + args)" % (HOOK_NAME, settings_path))
            return 0
        print("[%s] already installed in %s" % (HOOK_NAME, settings_path))
        return 0
    handler = _new_hook_handler(script_path)
    pre_tool_use.append({
        "matcher": "Bash|PowerShell",
        "hooks": [handler],
    })
    if settings_path.exists():
        shutil.copy2(settings_path, settings_path.with_suffix(settings_path.suffix + ".bak"))
    settings_path.parent.mkdir(parents=True, exist_ok=True)
    settings_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    print("[%s] installed hook in %s" % (HOOK_NAME, settings_path))
    print("      matcher: Bash|PowerShell")
    print("      command: %s %s" % (handler["command"], " ".join(handler["args"])))
    print("      (exec form: the interpreter and the script path are separate"
          " argv words)")
    print("      log:     %s" % log_path())
    print("Claude Code picks up settings changes automatically; restart it "
          "if the hook does not fire.")
    return 0


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def ensure_utf8_stdio():
    """Force UTF-8 (with replacement, never a crash) on stdin/stdout/stderr.

    Windows pipes default to the locale code page, which mangles (or fails
    to encode) non-ASCII commands and messages; Claude Code always speaks
    UTF-8 on these streams.
    """
    for stream_name in ("stdin", "stdout", "stderr"):
        stream = getattr(sys, stream_name, None)
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError, OSError):
            pass


def main(argv=None):
    ensure_utf8_stdio()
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
