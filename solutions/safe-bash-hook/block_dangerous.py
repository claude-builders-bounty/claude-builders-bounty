#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Claude Code pre-tool-use hook — 拦截危险 bash 命令

安装: 放到 ~/.claude/hooks/block_dangerous.py，然后在 settings 里注册。

行为:
  - 读 stdin 的 JSON（Claude Code 传进来的 tool 调用）
  - 命中危险模式 → 写日志 + stderr 说明 + exit 2（阻止执行）
  - 正常命令 → exit 0（放行，静默）

日志: ~/.claude/hooks/blocked.log
  每行: ISO时间 \t 项目路径 \t 命令
"""
from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

LOG = Path.home() / ".claude" / "hooks" / "blocked.log"

# (正则, 原因, 是否只在无 WHERE 时才算危险)
RULES: list[tuple[re.Pattern, str, bool]] = [
    (re.compile(r"\brm\s+(-[a-zA-Z]*r[a-zA-Z]*f[a-zA-Z]*|-[a-zA-Z]*f[a-zA-Z]*r[a-zA-Z]*)\s+", re.I),
     "rm -rf 会不可逆地删除目录", False),
    (re.compile(r"\brm\s+-[a-zA-Z]*r[a-zA-Z]*\s+/(\s|$)", re.I),
     "递归删除根目录", False),
    (re.compile(r":\(\)\s*\{\s*:\|\s*:\s*&\s*\}\s*;\s*:", re.I),
     "fork bomb", False),
    (re.compile(r"\bmkfs(\.\w+)?\b", re.I), "格式化文件系统", False),
    (re.compile(r"\bdd\s+.*\bof=/dev/[sh]d", re.I), "直接写裸设备", False),
    (re.compile(r"\bchmod\s+(-R\s+)?777\s+/", re.I), "把根目录权限设成 777", False),
    (re.compile(r"\bgit\s+push\b[^\n]*(--force|-f)\b", re.I),
     "git push --force 会覆盖远端历史", False),
    (re.compile(r"\bgit\s+reset\s+--hard\b", re.I),
     "git reset --hard 会丢弃未提交的改动", False),
    (re.compile(r"\bgit\s+clean\s+-[a-zA-Z]*[fd][a-zA-Z]*", re.I),
     "git clean -fd 会删除未跟踪文件", False),
    (re.compile(r"\bDROP\s+(TABLE|DATABASE|SCHEMA)\b", re.I), "DROP 会删表", False),
    (re.compile(r"\bTRUNCATE\s+TABLE\b", re.I), "TRUNCATE 会清空表", False),
    (re.compile(r"\bDELETE\s+FROM\b(?![\s\S]*?\bWHERE\b)", re.I),
     "DELETE FROM 没有 WHERE，会删掉整张表", False),
    (re.compile(r"\bUPDATE\s+\w+\s+SET\b(?![\s\S]*?\bWHERE\b)", re.I),
     "UPDATE 没有 WHERE，会改掉整张表", False),
    (re.compile(r"\balter\s+table\b[^\n]*\bdrop\s+column\b", re.I),
     "删列会丢数据", False),
]

# 明显只是「提到」这些词，不是执行
SAFE_CONTEXT = re.compile(
    r"(echo|printf|cat\s*<<|grep|rg|less|man|#|--help)\b", re.I)


def get_command(payload: dict) -> str:
    """从 hook 输入里取出要执行的 bash 命令。"""
    ti = payload.get("tool_input") or {}
    if isinstance(ti, str):
        return ti
    for key in ("command", "cmd", "script"):
        v = ti.get(key)
        if isinstance(v, str):
            return v
    return ""


def is_sql_context(cmd: str) -> bool:
    low = cmd.lower()
    return any(k in low for k in ("sqlite3", "psql", "mysql", ".sql", "sqlite"))


def check(cmd: str) -> tuple[bool, str]:
    """返回 (是否阻止, 原因)。"""
    if not cmd.strip():
        return False, ""

    stripped = cmd.strip()

    # 纯注释 / 只是打印出来看，不算执行
    if stripped.startswith("#"):
        return False, ""

    for pattern, reason, _ in RULES:
        if not pattern.search(cmd):
            continue

        # rm -rf 之类，出现在 echo/grep 里通常是举例，不是真要删
        if SAFE_CONTEXT.search(cmd) and "echo" in cmd.lower()[:20]:
            continue

        # 表名/结构类规则只在 SQL 上下文或明确 SQL 语句里生效
        if any(k in reason for k in ("表", "整张表", "删列", "清空表")):
            if not (is_sql_context(cmd) or re.search(
                    r"^\s*(DROP|TRUNCATE|DELETE|UPDATE|ALTER)\b", cmd, re.I)):
                continue

        return True, reason

    return False, ""


def log_block(cmd: str, reason: str, cwd: str) -> None:
    try:
        LOG.parent.mkdir(parents=True, exist_ok=True)
        with LOG.open("a", encoding="utf-8") as f:
            f.write(f"{datetime.now().isoformat(timespec='seconds')}\t{cwd}\t"
                    f"{reason}\t{cmd[:500]}\n")
    except Exception:
        pass  # 日志失败不能影响拦截


def main() -> int:
    try:
        raw = sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else {}
    except Exception:
        return 0  # 解析不了就放行，别卡住正常工作

    # 只关心 Bash 类工具
    tool = str(payload.get("tool_name") or "")
    if tool and "bash" not in tool.lower() and "shell" not in tool.lower():
        return 0

    cmd = get_command(payload)
    block, reason = check(cmd)
    if not block:
        return 0

    cwd = payload.get("cwd") or os.getcwd()
    log_block(cmd, reason, str(cwd))

    msg = (
        f"BLOCKED by safe-bash hook: {reason}\n"
        f"command: {cmd[:300]}\n\n"
        "This command was not executed. If it is genuinely what you need:\n"
        "  1. ask the user to confirm, then run it manually, or\n"
        "  2. narrow it down (add a WHERE clause, use `git push --force-with-lease`, "
        "delete a specific path instead of `rm -rf`).\n"
        "Blocked attempts are logged to ~/.claude/hooks/blocked.log"
    )
    sys.stderr.write(msg + "\n")
    return 2  # exit 2 = 阻止这次工具调用，stderr 会回给 Claude


if __name__ == "__main__":
    raise SystemExit(main())
