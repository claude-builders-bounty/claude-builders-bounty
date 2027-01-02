"""PreToolUse hook for Claude Code: блокирует опасные bash-команды.
Вход: JSON на stdin (tool_name, tool_input.command, cwd). Выход: exit 2 + сообщение Claude, если блок.
Лог: ~/.claude/hooks/blocked.log (время, команда, папка проекта).
Источник: claude-builders-bounty issue #3 (см. README.md).
"""
import json
import os
import re
import sys
from datetime import datetime

LOG = os.path.join(os.path.expanduser("~"), ".claude", "hooks", "blocked.log")

# (имя правила, регулярное выражение, флаги)
RULES = [
    ("rm -rf", re.compile(r"\brm\s+(-[a-zA-Z]*r[a-zA-Z]*f|-[a-zA-Z]*f[a-zA-Z]*r|-r\s+-f|-f\s+-r|--recursive\s+--force|--force\s+--recursive)\b"), 0),
    ("DROP TABLE", re.compile(r"\bdrop\s+table\b", re.I), 0),
    ("TRUNCATE", re.compile(r"\btruncate\s+(table\s+)?\w", re.I), 0),
    ("git push --force", re.compile(r"\bgit\s+push\b.*(--force\b|--force-with-lease|\s-f\b)"), 0),
]

DELETE_RE = re.compile(r"\bdelete\s+from\b", re.I)


def _delete_without_where(command: str) -> bool:
    """True, если в одном SQL-операторе есть DELETE FROM без WHERE."""
    for stmt in re.split(r";", command):
        if DELETE_RE.search(stmt) and not re.search(r"\bwhere\b", stmt, re.I):
            return True
    return False


def find_violation(command: str):
    for name, rx, flags in RULES:
        if rx.search(command):
            return name
    if _delete_without_where(command):
        return "DELETE FROM без WHERE"
    return None


def log_block(command: str, cwd: str, rule: str) -> None:
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    stamp = datetime.now().isoformat(timespec="seconds")
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(f"{stamp}\trule={rule}\tcwd={cwd}\tcommand={command!r}\n")


def main() -> int:
    try:
        data = json.load(sys.stdin)
    except Exception:
        return 0  # не JSON — не мешаем
    if data.get("tool_name") not in (None, "Bash"):
        return 0
    command = (data.get("tool_input") or {}).get("command") or ""
    cwd = data.get("cwd") or os.getcwd()
    rule = find_violation(command)
    if rule is None:
        return 0
    log_block(command, cwd, rule)
    sys.stderr.write(
        f"Команда заблокирована hook'ом: правило «{rule}». "
        "Сделай безопасный вариант (например, удаляй конкретные файлы, "
        "используй WHERE в DELETE, push без --force) или спроси пользователя.\n"
    )
    return 2


if __name__ == "__main__":
    sys.exit(main())
