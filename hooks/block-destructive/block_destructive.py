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

Install from this directory (see README.md):
  python3 block_destructive.py --install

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
import tempfile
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
SUDO_LONG_VALUES = {"--user", "--group", "--host", "--role", "--chdir"}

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
PS_ASSIGNMENT = re.compile(
    r"(?:\[[\w.]+\][ \t]*)?\$(?:[\w:]+|\{[^}]+\})"
    r"(?:[ \t]*,[ \t]*\$[\w:]+)*[ \t]*\+?=(?!=)")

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

ANSI_C_ESCAPES = {
    "a": "\a", "b": "\b", "e": "\x1b", "E": "\x1b", "f": "\f", "n": "\n",
    "r": "\r", "t": "\t", "v": "\v", "\\": "\\", "'": "'", '"': '"', "?": "?",
}
ANSI_C_BYTE = re.compile(r"\\(?:x([0-9a-fA-F]{1,2})|([0-7]{1,3}))")


def _read_single_quote(text, i):
    """Read '...' or Bash $'...' at i. Neither expands substitutions."""
    if text[i] == "'":
        j = text.find("'", i + 1)
        if j == -1:
            return text[i + 1:], len(text)
        return text[i + 1:j], j + 1

    # ANSI-C quoting. Consume escaped backslashes in pairs so \\x41
    # stays literal. An escaped apostrophe does not terminate the word.
    i += 2
    parts = []
    while i < len(text) and text[i] != "'":
        if text[i] == "\\" and i + 1 < len(text):
            byte = ANSI_C_BYTE.match(text, i)
            if byte:
                value = int(byte[1], 16) if byte[1] else int(byte[2], 8)
                parts.append(chr(value & 0xff))
                i = byte.end()
                continue
            escape = text[i + 1]
            parts.append(ANSI_C_ESCAPES.get(escape, "\\" + escape))
            i += 2
        else:
            parts.append(text[i])
            i += 1
    # Bash discards the rest of this quoted fragment after a NUL.
    return "".join(parts).partition("\0")[0], min(i + 1, len(text))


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


def _read_double_quote(text, i, ps=False, heredoc=False):
    """Read a "..." string starting at the opening quote at i.
    In Bash, preserve backslashes before ordinary characters (including
    SQL apostrophes). Record $(...) and `...` as
    executed substitutions. In ps mode: backtick escapes, $(...) substitutions.
    Unquoted heredocs expand like double quotes, but a literal double
    quote in the body neither opens nor closes a string.
    Returns (content, subs, index_after)."""
    parts = []
    subs = []
    j = i if heredoc else i + 1
    n = len(text)
    while j < n:
        c = text[j]
        if c == '"' and not heredoc:
            return "".join(parts), subs, j + 1
        if not ps and c == "\\" and j + 1 < n:
            nc = text[j + 1]
            if nc == "\n":
                j += 2
                continue
            if nc not in "$`\\" and (heredoc or nc != '"'):
                parts.append("\\")
            parts.append(nc)
            j += 2
            continue
        if ps and c == "`" and j + 1 < n:
            parts.append(text[j + 1])
            j += 2
            continue
        if c == "$" and text[j + 1:j + 2] == "(":
            k = _find_paren_close(text, j + 1, ps=ps)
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


def _find_paren_close(text, start, ps=False):
    """Index of the ')' matching the '(' at `start`, quote-aware.
    Returns len(text) when unbalanced."""
    depth = 0
    i = start
    n = len(text)
    while i < n:
        c = text[i]
        if c == "'" or (not ps and text.startswith("$'", i)):
            _, i = _read_single_quote(text, i)
            continue
        if c == '"':
            _, _, i = _read_double_quote(text, i, ps=ps)
            continue
        if c == ("`" if ps else "\\"):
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
        if c in " \t\r\n" or (not ps and c in ";|&<>()"):
            break
        if c == "'" or (not ps and text.startswith("$'", i)):
            content, i = _read_single_quote(text, i)
            parts.append(content)
            quoted = True
            continue
        if c == '"':
            content, _subs, i = _read_double_quote(text, i, ps=ps)
            parts.append(content)
            quoted = True
            continue
        if c == "\\" and i + 1 < n:
            quoted = True
            parts.append(text[i + 1])
            i += 2
            continue
        parts.append(c)
        i += 1
    return "".join(parts), i, quoted


# --------------------------------------------------------------------------
# tokenizers
# --------------------------------------------------------------------------

class Redirect(Word):
    """Redirection data and expansions, separate from the command argv."""

    def __init__(self, text, quoted=False, subs=None, fd="0"):
        super().__init__(text, quoted, subs)
        self.fd = fd


class LiteralPipe(Redirect):
    """Literal output from one pipeline stage, for supported SQL clients."""


class Heredoc(Redirect):
    def read_body(self, text, i, delimiter, strip_tabs):
        lines = []
        continued = []
        while i < len(text):
            end = text.find("\n", i)
            end = len(text) if end < 0 else end + 1
            line = text[i:end]
            i = end
            # Bash joins unquoted backslash-newlines before comparing
            # the logical line with the terminator.
            if not self.quoted and line.endswith("\\\n"):
                body = line[:-1]
                if (len(body) - len(body.rstrip("\\"))) % 2:
                    continued.append(body[:-1])
                    continue
            if continued:
                line = "".join(continued) + line
                continued.clear()
            if strip_tabs:
                line = line.lstrip("\t")
            if line.rstrip("\r\n") == delimiter:
                break
            lines.append(line)
        self.text = "".join(lines)
        if not self.quoted:
            self.text, self.subs, _ = _read_double_quote(self.text, 0, heredoc=True)
        return i


def tokenize_bash(text):
    """Tokenize a bash command string into WORD/OP/NL tokens.

    Conservative choices:
      * '#' starts a comment only at the beginning of a word;
      * quoted content is kept as literal text (marked quoted=True);
      * $(...) and `...` are recorded as executed substitutions (subs);
      * heredocs are read after the complete command line, preserving
        quotes, newlines and SQL comments as stdin data;
      * line continuations (backslash-newline) join the lines.
    """
    pending_docs = []
    redirect = None
    arithmetic_depth = 0
    tokens = []
    i = 0
    n = len(text)
    parts, quoted, subs = [], False, []
    word_start = True

    def flush():
        nonlocal parts, quoted, subs, redirect
        if parts or quoted or subs:
            value = "".join(parts)
            if redirect:
                # The target can contain executable substitutions. Only
                # a here-string supplies its own literal text as input.
                op, fd = redirect
                redirect = None
                tokens.append(Redirect(value if op == "<<<" else "", quoted, subs, fd))
            else:
                tokens.append(Word(value, quoted, subs))
        parts, quoted, subs = [], False, []

    while i < n:
        c = text[i]
        if c == "\n":
            flush()
            tokens.append((NL,))
            word_start = True
            i += 1
            for doc, delimiter, strip_tabs in pending_docs:
                i = doc.read_body(text, i, delimiter, strip_tabs)
            pending_docs.clear()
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
                quoted = True
                word_start = False
                i += 2
                continue
            parts.append(c)
            i += 1
            continue
        if c == "'" or text.startswith("$'", i):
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
        if c in ";|&" and not text.startswith("&>", i):
            flush()
            if text[i + 1:i + 2] == c:
                tokens.append((OP, c * 2))
                i += 2
            else:
                tokens.append((OP, c))
                i += 1
            word_start = True
            continue
        # Keep scanning arithmetic for substitutions. A left shift in
        # (( ... )) does not introduce a heredoc.
        if c == "(" and (arithmetic_depth or text.startswith("((", i)):
            arithmetic_depth += 1
        elif c == ")" and arithmetic_depth:
            arithmetic_depth -= 1
        if arithmetic_depth and text.startswith("<<", i):
            parts.append("<<")
            i += 2
            continue
        if c in "(){}" and (c in "()" or word_start):
            flush()
            tokens.append((OP, c))
            i += 1
            word_start = True
            continue
        if c in "<>" or text.startswith("&>", i):
            # Only adjacent, unquoted digits name a descriptor. A numeric
            # target of a preceding redirect is already spoken for.
            fd = "0" if c == "<" else "1"
            if (not redirect and c != "&" and not quoted and not subs
                    and re.fullmatch(r"[0-9]+", "".join(parts))):
                fd = "".join(parts).lstrip("0") or "0"
                parts.clear()
            flush()
            if text.startswith("<<", i):
                if text[i + 2:i + 3] == "<":
                    redirect = ("<<<", fd)
                    i += 3
                    word_start = True
                    continue
                # heredoc: << or <<-
                strip_tabs = text[i + 2:i + 3] == "-"
                i += 3 if strip_tabs else 2
                word_start = True
                while i < n and text[i] in " \t":
                    i += 1
                delimiter, i, literal = _scan_word(text, i)
                doc = Heredoc("", quoted=literal, fd=fd)
                tokens.append(doc)
                pending_docs.append((doc, delimiter, strip_tabs))
                continue
            # Keep >& and <& atomic: their ampersand is not a separator.
            op = next((op for op in ("&>>", "&>", ">>", ">|", ">&", "<&", "<>")
                       if text.startswith(op, i)), c)
            redirect = (op, fd)
            i += len(op)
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
            # A single quoted literal interpolated by itself has a known
            # value. Other subexpressions still need recursive analysis.
            if not content and len(sub_list) == 1:
                literal = re.fullmatch(r"\s*'((?:[^']|'')*)'\s*", sub_list[0])
                if literal:
                    content = literal[1].replace("''", "'")
                    sub_list = []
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
            while i < n:
                j = text.find("\n", i)
                line = text[i:(n if j == -1 else j)]
                if line.lstrip().startswith(closing):
                    # Leave any following separator or argument in place.
                    i += line.index(closing) + len(closing)
                    break
                body_lines.append(line)
                i = n if j == -1 else j + 1
            body = "\n".join(body_lines)
            if quote == '"':
                body, sub_list, _ = _read_double_quote(body, 0, ps=True, heredoc=True)
                subs.extend(sub_list)
            parts.append(body)
            quoted = True
            word_start = False
            continue
        if c in "[$" and word_start and not parts and (not tokens or tokens[-1] in (
                (NL,), (OP, ";"), (OP, "("), (OP, "{"))):
            # Assignments leave the RHS in command position, even with no
            # spaces around '='. Keep type annotations out of argv.
            assignment = PS_ASSIGNMENT.match(text, i)
            if assignment:
                i = assignment.end()
                continue
        if c == "$":
            j = i + 1
            if j < n and text[j] == "(":
                # A standalone subexpression occupies an argument slot,
                # just like (...) and @(...). Parse embedded ones in place.
                if word_start and not parts:
                    i = j
                    continue
                k = _find_paren_close(text, j, ps=True)
                subs.append(text[j + 1:k])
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

# Common cmdlets that evaluate a script block, including named parameters.
PS_BLOCK_INVOKERS = {"where-object", "foreach-object", "where", "foreach",
                     "group-object", "invoke-command", "icm", "?", "%"}
PS_BLOCK_PARAMS = {"-begin", "-process", "-end", "-parallel", "-filterscript",
                   "-scriptblock", "-property", "-proc"}
PS_BLOCK_SWITCHES = {"-verbose", "-debug", "-nonewscope", "-asjob", "-usessl"}
PS_COMMON_VALUES = {"-erroraction", "-ea", "-warningaction", "-wa", "-informationaction",
                    "-ia", "-outvariable", "-ov", "-errorvariable", "-ev", "-outbuffer",
                    "-ob", "-pipelinevariable", "-pv", "-progressaction", "-proga"}
PS_FLOW_BLOCKS = {"if", "elseif", "else", "for", "foreach", "while", "do", "try",
                  "catch", "finally", "trap", "switch", "begin", "process", "end"}


def _ps_method_calls(tokens):
    """Opening braces of literal script blocks invoked by a method."""
    stack = []
    invoked = set()
    for i, token in enumerate(tokens):
        if token == (OP, "{"):
            stack.append(i)
        elif token == (OP, "}") and stack:
            start = stack.pop()
            j = i + 1
            while j < len(tokens) and tokens[j] == (OP, ")"):
                j += 1
            if (j + 1 < len(tokens) and isinstance(tokens[j], Word)
                    and tokens[j].text.lower() in (".invoke", ".invokereturnasis")
                    and tokens[j + 1] == (OP, "(")):
                invoked.add(start)
    return invoked


def _ps_command(words):
    """First command after a possible assignment, including $r=switch."""
    i = 0
    while i < len(words):
        first = words[i].text
        if not first.startswith("$"):
            return first.lower()
        i += 1
        if "=" not in first:
            if i == len(words) or not words[i].text.startswith("="):
                return first.lower()
            first = words[i].text
            i += 1
        value = first.split("=", 1)[1]
        if value:
            return value.lower()
    return ""


def _ps_runs_block(tokens, i, words):
    # & ({ ... }) and . ({ ... }) also invoke the enclosed script block.
    j = i - 1
    while j >= 0 and tokens[j] == (OP, "("):
        j -= 1
    if j >= 0 and (tokens[j] == (OP, "&") or (
            isinstance(tokens[j], Word) and tokens[j].text == "." and not tokens[j].quoted)):
        return True
    command = _ps_command(words)
    if command in PS_FLOW_BLOCKS and command != "foreach":
        return True
    if command not in PS_BLOCK_INVOKERS:
        return False
    if command == "foreach" and i and tokens[i - 1] in ((OP, ")"), (NL,)):
        return True
    # Common switches take no argument. Skip them to find the parameter
    # binding the block, without treating e.g. -InputObject as an invoker.
    j = len(words) - 1
    while j >= 0:
        name = words[j].text.lower()
        if j and words[j - 1].text.lower() in PS_COMMON_VALUES:
            j -= 2
        elif (name.split(":", 1)[0] in PS_BLOCK_SWITCHES
              or (":" in name and name.split(":", 1)[0] in PS_COMMON_VALUES)):
            j -= 1
        else:
            return name in PS_BLOCK_PARAMS or name == command or name.endswith("=" + command)
    return False


def _ps_literal_args(tokens, start):
    """Flatten simple nested lists, retaining variable positions. Fall back
    to scanning executable expressions if any element is not simple data."""
    args = []
    depth = 1
    expect_value = True
    i = start + 1
    if (i + 2 < len(tokens) and isinstance(tokens[i], Word)
            and not tokens[i].quoted and tokens[i].text.lower() == "write-output"
            and isinstance(tokens[i + 1], Word) and tokens[i + 1].quoted
            and tokens[i + 2] == (OP, ")")):
        return [tokens[i + 1]], i + 2
    while i < len(tokens):
        token = tokens[i]
        if token in ((OP, ","), (OP, ";"), (NL,)):
            expect_value = True
        elif token == (OP, ")"):
            depth -= 1
            if not depth:
                return args, i
            expect_value = False
        elif expect_value and token == (OP, "("):
            depth += 1
        elif (expect_value and isinstance(token, Word)
              and (token.quoted or token.text.startswith("$") or token.text.isdecimal())):
            args.append(token)
            expect_value = False
        else:
            break
        i += 1
    return [], start


def _literal_sql_pipe(words):
    """Supply the next segment's default stdin before its own redirects.
    Check the consumer only after resolving wrappers and their stdin flags.
    """
    if any(isinstance(w, Redirect) and w.fd == "1" for w in words):
        return []
    argv, stdin = _argv_and_stdin(words)
    if not argv or any(word.subs for word in argv):
        return []
    args = [word.text for word in argv]
    args[0] = args[0].rsplit("/", 1)[-1]
    if args == ["cat"] and stdin and not isinstance(stdin, LiteralPipe) and not stdin.subs:
        return [LiteralPipe(stdin.text, quoted=True)]
    if args[0] == "echo" and len(args) > 1:
        if args[1] == "-n":
            return [LiteralPipe(" ".join(args[2:]), quoted=True)]
        if not re.match(r"^-[neE]+$", args[1]):
            return [LiteralPipe(" ".join(args[1:]) + "\n", quoted=True)]
    if len(args) == 2 and args[0] == "printf" and not re.search(r"%|\\(?!n)", args[1]):
        return [LiteralPipe(args[1].replace(r"\n", "\n"), quoted=True)]
    if len(args) == 3 and args[0] == "printf" and args[1] in ("%s", r"%s\n", "%s\n"):
        suffix = "" if args[1] == "%s" else "\n"
        return [LiteralPipe(args[2] + suffix, quoted=True)]
    return []


def split_segments(tokens, split_braces=False):
    """Keep each PowerShell expression or invoked block in its own command
    context. A pipeline inside parentheses must not split the outer argv.
    Skip data blocks as a whole, including their nested blocks."""
    invoked = _ps_method_calls(tokens) if split_braces else set()
    segments = []
    parents = []
    words = []
    in_switch = False
    skip_depth = 0
    literal_end = -1
    for i, token in enumerate(tokens):
        if i <= literal_end:
            continue
        if skip_depth:
            if token == (OP, "{"):
                skip_depth += 1
            elif token == (OP, "}"):
                skip_depth -= 1
            continue
        if isinstance(token, Word):
            words.append(token)
        elif split_braces and token in ((OP, "{"), (OP, "(")):
            brace = token == (OP, "{")
            if not brace:
                args, end = _ps_literal_args(tokens, i)
                if args:
                    literal_end = end
                    if words and words[-1].text == "@" and not words[-1].quoted:
                        words.pop()
                    # A standalone literal list is data. In an argument
                    # position its values belong to the outer command.
                    if ((words and _ps_command(words) not in PS_FLOW_BLOCKS)
                            or (i and tokens[i - 1] == (OP, "&"))):
                        words.extend(args)
                    else:
                        words.append(Word("", subs=[sub for arg in args for sub in arg.subs]))
                    continue
            if brace and not (in_switch or i in invoked or _ps_runs_block(tokens, i, words)):
                skip_depth = 1
                continue
            if not brace and words:
                # The expression still supplies an argument even when its
                # value is unknown. Do not let -o consume the next flag.
                words.append(Word(""))
            parents.append((words, in_switch))
            in_switch = brace and _ps_command(words) == "switch"
            words = []
        elif split_braces and token in ((OP, "}"), (OP, ")")) and parents:
            segments.append(words)
            words, in_switch = parents.pop()
        elif (token == (NL,) or (token[0] == OP and token[1] in SEGMENT_BREAK_OPS)
              or (not split_braces and token == (OP, ")"))):
            # In Bash ')' ends a subshell or a case pattern. The command
            # after the pattern has its own executable and arguments.
            # A control-flow body may start on the next line.
            if (split_braces and token == (NL,) and _ps_command(words) in PS_FLOW_BLOCKS
                    and i and tokens[i - 1] != (OP, "}")):
                continue
            segments.append(words)
            if not split_braces and token == (OP, "|"):
                literal_end = i
                while literal_end + 1 < len(tokens) and tokens[literal_end + 1] == (NL,):
                    literal_end += 1
                words = _literal_sql_pipe(words)
            else:
                words = []
    segments.append(words)
    segments.extend(parent for parent, _ in parents)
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
            # The body begins after a separator, in the next segment.
            # Even a literal "do" in the list is data. Substitutions have
            # already been analysed by analyze_words.
            return None, None
        if low in CONTROL_WORDS:
            i += 1
            continue
        if text.startswith("$"):
            i += 1
            continue
        if ASSIGN_RE.match(text):
            i += 1
            continue
        low = base_name(low)
        if low in PREFIX_WRAPPERS:
            i += 1
            if low in ("sudo", "doas"):
                while i < n:
                    flag = words[i].text
                    if (flag in SUDO_VALUE_FLAGS or flag in SUDO_LONG_VALUES
                            or re.fullmatch(r"-[nEHSk]+[uUgGhrCD]", flag)):
                        i += 2
                    elif flag.startswith("-"):
                        i += 1
                    else:
                        break
            elif low == "env":
                while i < n and (ASSIGN_RE.match(words[i].text)
                                 or words[i].text.startswith("-")):
                    i += 2 if words[i].text in ("-u", "--unset", "-C", "--chdir") else 1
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
# Only at a statement boundary, never a SELECT alias, column or function.
TRUNCATE_RE = re.compile(r"(?:^|;)\s*truncate\s+(?=[^\s(;])", re.IGNORECASE)
# T-SQL can omit the previous statement's semicolon, but TABLE
# is mandatory here. A column named truncate is insufficient.
TSQL_TRUNCATE_RE = re.compile(r"(?<![\w$@.])truncate\s+table\s+(?=[^\s(;])", re.IGNORECASE)
PSQL_META_RE = re.compile(
    r"\\(g|gx|gexec|gset|echo|qecho|set|timing|connect|c|pset|d|dt|du|dn|l|conninfo|x)\b")
TSQL_FAMILY = {"sqlcmd", "osql", "invoke-sqlcmd"}
DELETE_SCOPE_RE = re.compile(
    r"[()]|(?<![\w$])(?:(delete\s+from)|where|returning)(?![\w$])", re.IGNORECASE)

# A later statement at the same nesting level cannot filter a T-SQL
# DELETE, even if the statement separator was omitted.
TSQL_DELETE_SCOPE_RE = re.compile(
    DELETE_SCOPE_RE.pattern + r"|(?<![\w$@.#])(?:select|update|insert|merge)(?![\w$])",
    re.IGNORECASE)

# Executables that are themselves a bare SQL statement typed into the shell.
BARE_SQL_EXES = {"drop", "delete"}  # `truncate` has its own coreutils-aware branch


DOLLAR_TAG_RE = re.compile(r"(?<![\w$])\$(?:[^\W\d]\w*)?\$")


def _psql_meta_end(text, i):
    """Stop at a newline, another metacommand or the SQL resume marker."""
    quote = None
    while i < len(text) and text[i] != "\n":
        c = text[i]
        if quote:
            if c == "\\" and quote == "'" and text[i + 1:i + 2] != "\n":
                i += 2
                continue
            if c == quote:
                if text[i + 1:i + 2] == quote:
                    i += 2
                    continue
                quote = None
        elif c in "'\"`":
            quote = c
        elif c == "\\":
            return i + 2 if text.startswith("\\\\", i) else i
        i += 1
    return i


def _sql_clean(text, exe_name):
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
    hash_comment = exe_name in MYSQL_FAMILY
    dollar_quote = exe_name in POSTGRES_FAMILY
    nested_comments = dollar_quote or exe_name in TSQL_FAMILY
    quotes = {"'": "'", '"': '"'}
    if hash_comment or exe_name == "sqlite3":
        quotes["`"] = "`"
    if exe_name == "sqlite3" or exe_name in TSQL_FAMILY:
        quotes["["] = "]"
    out = []
    i = 0
    n = len(text)
    while i < n:
        c = text[i]
        if c in quotes:
            end = quotes[c]
            # PostgreSQL only interprets backslashes in E'...' strings.
            # MySQL's default mode also allows them in ordinary strings.
            escapes = (hash_comment and c in ("'", '"')) or (
                dollar_quote and c == "'" and i > 0 and text[i - 1] in "Ee"
                and (i == 1 or not (text[i - 2].isalnum() or text[i - 2] in "_$")))
            i += 1
            while i < n:
                if escapes and text[i] == "\\":
                    i += 2
                    continue
                if text[i] == end:
                    if text[i + 1:i + 2] == end:
                        i += 2
                        continue
                    i += 1
                    break
                i += 1
            out.append(" '' ")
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
        if dollar_quote and c == "\\":
            meta = PSQL_META_RE.match(text, i)
            if meta:
                # A send command ends the query. A display/setting
                # command leaves any pending SQL buffer intact.
                out.append(";" if meta[1].startswith("g") else " ")
                i = _psql_meta_end(text, meta.end())
                continue
        if hash_comment and text.startswith("/*!", i):
            # MySQL executes these comments when the version gate is
            # satisfied. Assume it can be, and retain surrounding clauses.
            end = text.find("*/", i + 3)
            if end != -1:
                body = re.sub(r"^\d{5,6}\b", "", text[i + 3:end])
                out.extend((" ", _sql_clean(body, exe_name), " "))
                i = end + 2
                continue
        if text.startswith("/*", i):
            level = 1
            i += 2
            while i < n and level:
                if text.startswith("*/", i):
                    level -= 1
                    i += 2
                elif nested_comments and text.startswith("/*", i):
                    level += 1
                    i += 2
                else:
                    i += 1
            out.append(" ")
            continue
        # MySQL parses 2--1 as arithmetic, not the start of a comment.
        if (c == "#" and hash_comment) or (
                text.startswith("--", i) and
                (not hash_comment or i + 2 == n or text[i + 2].isspace())):
            j = text.find("\n", i)
            i = n if j == -1 else j
            out.append(" ")
            continue
        out.append(c)
        i += 1
    return "".join(out)


MYSQL_FAMILY = {"mysql", "mysqlsh", "mariadb"}
POSTGRES_FAMILY = {"psql"}


def _unfiltered_delete(statement, tsql=False):
    """Each parenthesized scope owns its pending DELETE. A sibling CTE
    cannot supply a WHERE for a DELETE whose scope already closed."""
    pending = [False]
    pattern = TSQL_DELETE_SCOPE_RE if tsql else DELETE_SCOPE_RE
    for match in pattern.finditer(statement):
        token = match[0]
        if token == "(":
            pending.append(False)
        elif token == ")":
            if pending[-1]:
                return True
            if len(pending) > 1:
                pending.pop()
        elif match[1]:  # DELETE FROM
            if pending[-1]:
                return True
            pending[-1] = True
        elif token.lower() == "where":
            pending[-1] = False
        elif pending[-1]:  # RETURNING or a new statement
            return True
    return any(pending)


def _sql_reasons_in_text(text, exe_name=None):
    """Check one chunk of SQL text. Comments and quoted literals are
    stripped first: `DELETE FROM t -- WHERE id=1` has no real WHERE, and
    `DELETE FROM t WHERE note = 'drop table x'` really has one."""
    text = _sql_clean(text, exe_name)
    reasons = []
    if DROP_TABLE_RE.search(text):
        reasons.append("sql_drop_table")
    tsql = exe_name in TSQL_FAMILY
    if TRUNCATE_RE.search(text) or (tsql and TSQL_TRUNCATE_RE.search(text)):
        reasons.append("sql_truncate")
    if any(_unfiltered_delete(stmt, tsql) for stmt in text.split(";")):
        reasons.append("sql_delete_without_where")
    return reasons


# Query options and common options taking a non-SQL value. In particular,
# psql -n takes no value and mysql -p has an optional attached password.
PSQL_QUERIES = {"-c", "--command"}
PSQL_VALUES = {"-d", "-h", "-p", "-U", "-P", "-v", "-f", "--file", "-F", "-o", "-L", "-R", "-T",
               "--host", "--port", "--username", "--dbname", "--set", "--variable",
               "--pset", "--output", "--log-file", "--field-separator", "--record-separator",
               "--table-attr"}
MYSQL_QUERIES = {"-e", "--execute"}
MYSQL_VALUES = {"-D", "-h", "-P", "-u", "-S", "--host", "--port", "--user",
                "--database", "--socket"}
OTHER_QUERIES = {"-c", "-e", "-C", "--query", "--execute"}
OTHER_VALUES = {"-d", "-D", "-h", "-p", "-P", "-U", "-u", "-n",
                "--host", "--port", "--user", "--database", "--dbname"}


def _sql_payload_words(words, exe_name, stdin=None):
    """Yield query arguments separately from positional SQL (e.g. stdin).
    The first option taking a value ends a short-option cluster."""
    if isinstance(stdin, LiteralPipe):
        if exe_name in {"sqlite3", "duckdb"}:
            # Only a bare client or a single database name, never db QUERY.
            if len(words) > 1 or (words and words[0].text.startswith("-")):
                stdin = None
        elif exe_name not in {"psql", "mysql", "mariadb"}:
            stdin = None
    clustered = exe_name in POSTGRES_FAMILY or exe_name in MYSQL_FAMILY
    if exe_name in POSTGRES_FAMILY:
        queries, values = PSQL_QUERIES, PSQL_VALUES
    elif exe_name in MYSQL_FAMILY:
        queries, values = MYSQL_QUERIES, MYSQL_VALUES
    else:
        queries, values = OTHER_QUERIES, OTHER_VALUES
    args = iter(word.text for word in words)
    operands = []
    # Delay emission until we know whether psql is in list-only mode.
    payloads = []
    # psql reads stdin by default, or explicitly via -f - even when
    # another -c / -f was supplied. Parse flags once, including clusters.
    explicit_input = stdin_requested = False
    for arg in args:
        if exe_name == "psql" and arg == "--":
            operands.extend(args)
            break
        if exe_name == "psql" and arg == "--list":
            return
        if clustered and arg in ("--help", "--version", "-V", "-?"):
            return
        if ((exe_name == "invoke-sqlcmd" and arg.lower() == "-query")
                or (exe_name in ("sqlcmd", "osql") and arg in ("-Q", "-q"))):
            payloads.append(next(args, ""))
        elif arg.startswith("--"):
            opt, sep, value = arg.partition("=")
            if opt in values:
                value = value if sep else next(args, "")
                if opt == "--file":
                    explicit_input = True
                    stdin_requested |= value in ("-", "/dev/stdin", "/dev/fd/0")
            elif opt in queries:
                explicit_input = True
                payloads.append(value if sep else next(args, ""))
            elif sep and opt != "--password":
                payloads.append(value)
        elif arg.startswith("-") and arg != "-":
            # Only psql and MySQL are scanned for short-option clusters.
            flags = arg[1:] if clustered else arg[1:2]
            for i, flag in enumerate(flags, 2):
                if exe_name == "psql" and flag == "l":
                    return
                if "-" + flag in queries:
                    explicit_input = True
                    payloads.append(arg[i:] or next(args, ""))
                    break
                if "-" + flag in values:
                    value = arg[i:] or next(args, "")
                    if flag == "f":
                        explicit_input = True
                        stdin_requested |= value in ("-", "/dev/stdin", "/dev/fd/0")
                    break
                if flag == "p" and exe_name in MYSQL_FAMILY:
                    break
        else:
            operands.append(arg)
    yield from payloads
    if stdin is not None and (not clustered or not explicit_input or stdin_requested):
        yield stdin.text
    yield from operands
    # psql positional arguments are database and user, not one SQL string.
    if len(operands) > 1 and exe_name not in POSTGRES_FAMILY:
        yield " ".join(operands)


def sql_reasons(words, exe_name, stdin=None):
    found = set()
    for text in _sql_payload_words(words, exe_name, stdin):
        found.update(_sql_reasons_in_text(text, exe_name))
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


def shell_c_operand(words, powershell=False, stdin=None, bash=False):
    """Scan interpreter options, stopping at the first script or filename."""
    if powershell:
        for index, word in enumerate(words):
            text = word.text.lower()
            if text == "-command" or (text.startswith("-") and not text.startswith("--")
                                      and "c" in text[1:]):
                return words[index + 1:]
        return []

    command = read_stdin = False
    noexec = interactive = False
    i = 0
    while i < len(words):
        opt = words[i].text
        if opt in ("-", "--"):
            i += 1
            break
        if not opt.startswith(("-", "+")):
            break
        i += 1
        if opt.startswith("--"):
            if opt in ("--rcfile", "--init-file"):
                i += 1
            continue
        enabled = opt.startswith("-")
        for flag in opt[1:]:
            if flag in "oO":
                # Each option consumes a name, even inside a cluster.
                if i < len(words) and flag == "o" and words[i].text == "noexec":
                    noexec = enabled
                i += 1
            elif flag == "n":
                noexec = enabled
            elif enabled:
                command |= flag == "c"
                read_stdin |= flag == "s"
                interactive |= flag == "i"
    # Interactive Bash ignores noexec. Expansions in the calling shell
    # were already inspected independently of the script.
    if bash and noexec and not interactive:
        return []
    if command:
        # Arguments following the script are $0, $1 ... and remain data.
        return words[i:i + 1]
    if (stdin is not None and not isinstance(stdin, LiteralPipe)
            and (read_stdin or i == len(words))):
        return [stdin]
    return []


def _argv_and_stdin(words, stdin=None):
    """The last redirect on descriptor zero overrides inherited stdin."""
    argv = []
    for word in words:
        if isinstance(word, Redirect):
            if word.fd == "0":
                stdin = word
        else:
            argv.append(word)
    return argv, stdin


def _exec_command(exe_name, words):
    """Return the remote command and whether exec forwards local stdin."""
    kubectl = exe_name == "kubectl"
    compose = exe_name == "docker-compose"
    i = 0
    # A global option can itself have a value named "compose" or "exec".
    docker_values = {"-c", "--context", "-H", "--host", "--config", "-l", "--log-level",
                     "--tlscacert", "--tlscert", "--tlskey"}
    if exe_name == "docker":
        while i < len(words) and words[i].text.startswith("-"):
            i += 2 if words[i].text in docker_values else 1
        if i < len(words) and words[i].text == "compose":
            compose = True
            i += 1

    if compose:
        # Only the subcommand counts. "exec" may be a project name or
        # part of the arguments passed to another command such as run.
        compose_values = docker_values | {
            "-p", "--project-name", "-f", "--file", "--profile", "--env-file",
            "--project-directory", "--workdir", "--ansi", "--parallel", "--progress",
            "--insecure-registry",
        }
        while i < len(words) and words[i].text.startswith("-"):
            i += 2 if words[i].text in compose_values else 1
    else:
        while i < len(words) and words[i].text != "exec":
            i += 1
    if i >= len(words) or words[i].text != "exec":
        return [], False
    i += 1

    interactive = compose
    detached = False
    stdin_flag = "--stdin" if kubectl else "--interactive"
    if kubectl:
        values = {"-n", "--namespace", "-c", "--container", "--context", "--kubeconfig"}
    else:
        values = {"-u", "--user", "-w", "--workdir", "-e", "--env", "--env-file",
                  "--detach-keys"}
        if compose:
            values.add("--index")
    have_target = False
    while i < len(words):
        arg = words[i].text
        if arg == "--":
            # Before the target this terminates options. After the pod
            # it separates kubectl arguments from the remote command.
            i += 1 if have_target else 2
            break
        if arg.startswith("-"):
            flag, sep, value = arg.partition("=")
            enabled = not sep or value.lower() in ("1", "t", "true")
            i += 1
            if flag.startswith("--"):
                if flag == stdin_flag:
                    interactive = enabled
                elif not kubectl and flag == "--detach":
                    detached = enabled
                elif flag in values and not sep:
                    i += 1
                continue

            # Only the last boolean takes an explicit value (-it=false).
            # A value option consumes the suffix (-iuroot) or the next word.
            for pos, short in enumerate(flag[1:], 1):
                last = pos == len(flag) - 1
                if "-" + short in values:
                    if last and not sep:
                        i += 1
                    break
                if short == "i":
                    interactive = not last or enabled
                elif not kubectl and short == "d":
                    detached = not last or enabled
                elif short not in ("qt" if kubectl else "tT"):
                    break
        elif have_target:
            break
        else:
            have_target = True
            i += 1
            if not kubectl:
                break
    return words[i:], interactive and not detached


def analyze_words(words, dialect, depth=0, stdin=None):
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

    # All substitutions above run, even in an overridden redirection.
    words, stdin = _argv_and_stdin(words, stdin)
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
        elif exe_name in PS_SHELLS:
            for word in shell_c_operand(rest, powershell=True):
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
        elif exe_name in BASH_SHELLS:
            if exe_name == "busybox" and rest and rest[0].text in BASH_SHELLS:
                rest = rest[1:]
            scripts = shell_c_operand(rest, stdin=stdin, bash=exe_name == "bash")
            for word in scripts:
                for token_list in split_segments(tokenize(word.text, dialect)):
                    for reason in analyze_words(token_list, dialect, depth + 1):
                        if reason not in reasons:
                            reasons.append(reason)
        elif exe_name == "eval":
            # Bash joins all operands with spaces, then parses them again.
            if rest and rest[0].text == "--":
                rest = rest[1:]
            script = " ".join(word.text for word in rest)
            segments = split_segments(tokenize(script, dialect))
            # Multiple commands may consume different parts of the stream.
            inherited = stdin if len(segments) == 1 else None
            for token_list in segments:
                for reason in analyze_words(token_list, dialect, depth + 1, inherited):
                    if reason not in reasons:
                        reasons.append(reason)
        elif exe_name == "xargs":
            if rest:
                for reason in analyze_words(rest, dialect, depth + 1):
                    if reason not in reasons:
                        reasons.append(reason)

    if exe_name in DB_CLIENTS:
        reasons.extend(sql_reasons(rest, exe_name, stdin))
    elif exe_name in BARE_SQL_EXES or exe_name == "truncate":
        # Flag-like arguments belong to the coreutils utility. Preserve
        # quoted SQL names, especially DELETE FROM "where".
        if exe_name != "truncate" or not any(w.text.startswith("-") for w in rest):
            stmt = " ".join([exe_name] + [
                '""' if w.quoted and w.text.lower() == "where" else w.text for w in rest])
            reasons.extend(_sql_reasons_in_text(stmt))

    # Container/remote wrappers: `docker exec <c> ...`, `kubectl exec <c> -- ...`
    if exe_name in ("docker", "docker-compose", "podman", "kubectl", "helm"):
        inner, forward = _exec_command(exe_name, rest)
        if inner:
            for reason in analyze_words(inner, dialect, depth + 1, stdin if forward else None):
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
        words = shlex.split(text, posix=(os.name != "nt"))
        if os.name == "nt":
            # Non-POSIX shlex preserves backslashes AND the outer quotes
            # used by the two older Windows installers.
            return [w[1:-1] if w.startswith('"') and w.endswith('"') else w
                    for w in words]
        return words
    except ValueError:
        return []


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
    if handler.get("async") or handler.get("asyncRewake"):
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


def _copy_hook(destination):
    """Update the default copy atomically, including on an empty home."""
    source = Path(__file__).resolve()
    if destination.is_symlink():
        raise OSError("refusing to overwrite a symlink: %s" % destination)
    if source == destination:
        return
    if destination.is_file() and destination.read_bytes() == source.read_bytes():
        return
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=destination.parent, delete=False) as tmp:
        staging = Path(tmp.name)
    try:
        shutil.copyfile(source, staging)
        staging.replace(destination)
    finally:
        staging.unlink(missing_ok=True)


def install(settings_path, script_path, copy_hook=False):
    settings_path = Path(settings_path).expanduser()
    script_path = Path(script_path).expanduser()
    if not copy_hook and not script_path.is_file():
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

    if copy_hook:
        try:
            _copy_hook(script_path)
        except OSError as error:
            sys.stderr.write("[%s] ERROR: cannot install script: %s\n" % (HOOK_NAME, error))
            return 1
    script_path = script_path.resolve()

    def covers_shell_tools(matcher):
        """Recognize simple tool lists and anchored alternatives only.
        Never execute a user-supplied regex or discard its prefix/suffix."""
        if matcher is None or matcher in ("", "*", ".*"):
            return True
        if not isinstance(matcher, str):
            return False
        if re.fullmatch(r"[a-zA-Z0-9_ ,|-]+", matcher):
            names = {name.strip() for name in re.split(r"[,|]", matcher)}
        else:
            group = re.fullmatch(r"\^?\((?:\?:)?([a-zA-Z0-9_|-]+)\)\$?", matcher)
            pattern = group[1] if group else matcher
            parts = pattern.split("|")
            if not all(re.fullmatch(r"\^?[a-zA-Z0-9_-]+\$?", part) for part in parts):
                return False
            names = {part.strip("^$") for part in parts}
        return {"Bash", "PowerShell"} <= names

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
                        help="copy and register the hook (registration only "
                             "with --settings or --script-path)")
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
                       args.script_path or DEFAULT_HOOK_SCRIPT,
                       copy_hook=args.settings is None and args.script_path is None)
    stdin_text = sys.stdin.read()
    return run_hook(stdin_text, args.output)


if __name__ == "__main__":
    sys.exit(main())
