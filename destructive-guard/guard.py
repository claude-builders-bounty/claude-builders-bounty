"""A conservative static PreToolUse guard, not a sandbox or a SQL parser."""
from __future__ import annotations
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import shlex
import sys


def sql_reason(sql: str) -> str | None:
    # Remove comments and string contents before looking for a WHERE clause.
    # Keep quoted identifiers separate from keywords too.
    clean = re.sub(r"--[^\n]*|/\*.*?\*/|'(?:''|[^'])*'|\"(?:\"\"|[^\"])*\"|`[^`]*`",
                   ' ', sql, flags=re.S)
    for statement in clean.split(';'):
        tokens = re.findall(r'[A-Za-z_]+|[()]', statement.upper())
        depth = 0
        for i, token in enumerate(tokens):
            if token == '(':
                depth += 1
            elif token == ')':
                depth -= 1
            if token == 'DROP' and i+1 < len(tokens) and tokens[i+1] == 'TABLE':
                return 'DROP TABLE destroys a table'
            if token == 'TRUNCATE':
                return 'TRUNCATE deletes all rows'
            if token == 'DELETE' and i+1 < len(tokens) and tokens[i+1] == 'FROM':
                nested = depth
                has_where = False
                for following in tokens[i+2:]:
                    if following == '(':
                        nested += 1
                    elif following == ')':
                        nested -= 1
                    elif nested == depth and following == 'RETURNING':
                        break
                    elif nested == depth and following == 'WHERE':
                        has_where = True
                        break
                if not has_where:
                    return 'DELETE FROM without WHERE deletes all rows'
    return None


def inspect(command: str, depth: int = 0) -> str | None:
    if depth > 6:
        return 'Nested shell depth exceeds static inspection limit'
    # Dynamic execution cannot be safely proved harmless by this static guard.
    if '$(' in command or '`' in command or '<(' in command or '>(' in command:
        return 'Shell substitution requires manual inspection'
    try:
        lex = shlex.shlex(command, posix=True, punctuation_chars=';&|()<>\n')
        lex.whitespace = ' \t\r'
        lex.whitespace_split = True
        tokens = list(lex)
    except ValueError:
        return 'Malformed shell quoting; refusing an uninspectable command'
    segments, current = [], []
    for word in tokens + [';']:
        if word and all(c in ';&|()<>\n' for c in word):
            if current:
                segments.append(current)
            current = []
        else:
            current.append(word)
    for words in segments:
        executable = words[0].rsplit('/', 1)[-1]
        if executable in ('echo', 'printf') and '|' not in command:
            continue
        # Inspect command words even after env/sudo/command wrappers.
        for i, word in enumerate(words):
            base = word.replace('\\', '/').rsplit('/', 1)[-1]
            tail = words[i+1:]
            if base == 'rm':
                options = []
                for arg in tail:
                    if arg == '--':
                        break
                    if arg.startswith('-'):
                        options.append(arg)
                recursive = any(x == '--recursive' or (x.startswith('-') and not x.startswith('--') and ('r' in x or 'R' in x)) for x in options)
                force = any(x == '--force' or (x.startswith('-') and not x.startswith('--') and 'f' in x) for x in options)
                if recursive and force:
                    return 'rm combines recursive and force flags'
            if base == 'git' and 'push' in tail:
                args = tail[tail.index('push')+1:]
                if any(x in ('--force', '--force-with-lease', '--force-if-includes') or x.startswith('--force-with-lease=')
                       or (x.startswith('-') and not x.startswith('--') and 'f' in x) or x.startswith('+') for x in args):
                    return 'Force-pushing may overwrite remote history'
        if executable in ('eval', 'source', '.'):
            return 'Dynamic shell execution requires manual inspection'
        if executable in ('bash', 'sh', 'zsh', 'dash'):
            for i, arg in enumerate(words[1:], 1):
                if arg.startswith('-') and 'c' in arg and i+1 < len(words):
                    reason = inspect(words[i+1], depth+1)
                    if reason:
                        return reason
        # Ignore quoted documentation printed by echo/printf unless it is piped
        # onward; SQL in a database client's argument or a heredoc remains checked.
        reason = sql_reason(' '.join(words))
        if reason:
            return reason
    return None


def process(payload: dict, log_path: Path) -> tuple[int, str]:
    if payload.get('tool_name') != 'Bash':
        return 0, ''
    command = payload.get('tool_input', {}).get('command')
    if not isinstance(command, str):
        return 2, 'Blocked: Bash input has no string command.'
    reason = inspect(command)
    if not reason:
        return 0, ''
    event = {'timestamp': datetime.now(timezone.utc).isoformat(),
             'command': command, 'project_path': payload.get('cwd', ''), 'reason': reason}
    try:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(log_path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        with os.fdopen(fd, 'a', encoding='utf-8') as stream:
            stream.write(json.dumps(event, ensure_ascii=False) + '\n')
    except OSError:
        return 2, f'Blocked: {reason}. Audit log could not be written.'
    return 2, f'Blocked: {reason}. Use a scoped, reversible command or request human review.'


def main() -> int:
    try:
        raw = sys.stdin.read(1_000_001)
        if len(raw) > 1_000_000:
            raise ValueError('Input too large')
        payload = json.loads(raw)
        if not isinstance(payload, dict):
            raise ValueError('Input must be an object')
        code, message = process(payload, Path.home() / '.claude/hooks/blocked.log')
    except (ValueError, TypeError, AttributeError):
        code, message = 2, 'Blocked: malformed hook input.'
    if message:
        print(message, file=sys.stderr)
    return code


if __name__ == '__main__':
    raise SystemExit(main())
