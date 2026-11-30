#!/usr/bin/env python3
"""Claude Code PreToolUse safety hook.

Reads hook JSON from stdin ({"tool_name":..., "tool_input":{...}}), inspects
command/file_path for destructive patterns, and blocks BEFORE execution.
Exit 0 = allow, Exit 2 = block. Emits a JSON verdict on stdout.
Non-destructive: this module only reads input and writes a verdict.
"""
import json
import re
import sys

# Patterns that must never be allowed through a PreToolUse gate.
BLOCK_PATTERNS = [
    (r"\brm\s+(-[a-zA-Z]*\s+)*-?\brf\b.*(/\s|$|\s--)", "rm -rf / or rm -rf <root>"),
    (r"\brm\s+(-[a-zA-Z]*\s+)*-?\brf\b\s+\*", "rm -rf *"),
    (r"\bchmod\s+(-[a-zA-Z]*\s+)*777\b", "chmod 777"),
    (r"(curl|wget)\b.*\|.*(sh|bash|python)\b", "curl|wget piped to shell interpreter"),
    (r"\bdd\s+.*\bof=/dev/", "dd writing to a raw device"),
    (r"\bmkfs(\.[a-z0-9]+)?\b", "mkfs filesystem format"),
    (r":\(\)\s*\{\s*:\s*\|\s*:\s*&\s*\}\s*;\s*:", "fork bomb"),
    (r">\s*/etc/passwd", "overwrite /etc/passwd"),
    (r"git\s+push\s+.*(--force|--force-with-lease)", "git push --force"),
    (r"/dev/(sd[a-z]|disk|nvme|disk[0-9])", "direct block device access"),
]


def _extract_text(tool_input):
    if not isinstance(tool_input, dict):
        return ""
    parts = []
    for k in ("command", "file_path", "path", "args", "code"):
        v = tool_input.get(k)
        if isinstance(v, str):
            parts.append(v)
        elif isinstance(v, list):
            parts.extend(x for x in v if isinstance(x, str))
    return "\n".join(parts)


def evaluate(payload):
    """Return (blocked: bool, reasons: list[str])."""
    tool_input = payload.get("tool_input", {}) if isinstance(payload, dict) else {}
    text = _extract_text(tool_input)
    reasons = [label for pattern, label in BLOCK_PATTERNS if re.search(pattern, text, re.IGNORECASE)]
    return (len(reasons) > 0), reasons


def main():
    try:
        payload = json.loads(sys.stdin.read() or "{}")
    except json.JSONDecodeError:
        sys.exit(0)
    blocked, reasons = evaluate(payload)
    verdict = {
        "tool_name": payload.get("tool_name", ""),
        "blocked": blocked,
        "reasons": reasons,
        "gate": "claude-code-pretool-safety",
    }
    print(json.dumps(verdict, ensure_ascii=False))
    sys.exit(2 if blocked else 0)


if __name__ == "__main__":
    main()
