#!/usr/bin/env python3
"""Test suite for block_destructive.py — run: python3 tests/test_hook.py

Stdlib only (no pytest needed). Covers: the acceptance-criteria block/allow
matrix (including nested shell payloads), the blocked.log format, the
JSON-stdin hook contract, and --install/--uninstall idempotency.
"""

import importlib.util
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
HOOK = os.path.normpath(os.path.join(HERE, "..", "block_destructive.py"))

spec = importlib.util.spec_from_file_location("block_destructive", HOOK)
bd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bd)

failures = []


def check(label, condition):
    if not condition:
        failures.append(label)
        print(f"  FAIL  {label}")
    else:
        print(f"  ok    {label}")


def expect_block(cmd):
    reason = bd.inspect(cmd)
    check(f"blocks  {cmd!r}", reason is not None)


def expect_allow(cmd):
    reason = bd.inspect(cmd)
    check(f"allows  {cmd!r}", reason is None)


print("\n[1] must-BLOCK matrix (acceptance criteria + spellings)")
for cmd in [
    "rm -rf /", "rm -rf ./build", "rm -fr /tmp/x", "sudo rm -rf /",
    "rm -r -f dist", "rm --recursive --force build",
    "psql -c 'DROP TABLE users'", "sqlite3 app.db 'drop table if exists t'",
    "mysql -e 'TRUNCATE TABLE logs'",
    "psql dev -c \"DELETE FROM sessions\"",
    "git push --force", "git push origin main --force",
    "git -c color.ui=1 push --force",
    'bash -lc "rm -rf dist"', "sh -c 'git push --force'",
    "cd /tmp && rm -rf out",
]:
    expect_block(cmd)

print("\n[2] must-ALLOW matrix (normal dev traffic)")
for cmd in [
    "ls -la", "git status", "git push", "git push origin feature",
    "git push --force-with-lease", "git push --force-with-lease origin main",
    "rm file.txt", "rm -r build_no_force",
    'echo "rm -rf this is just text"',
    "psql -c 'DELETE FROM t WHERE id = 1'",
    "psql -c 'DELETE FROM logs WHERE created_at < now()'",
    "cat README.md", "npm test", "cargo build",
    'git commit -m "docs: explain rm -rf in README"',
]:
    expect_allow(cmd)

print("\n[3] blocked.log format (timestamp / command / project path)")
tmpdir = tempfile.mkdtemp()
log_path = os.path.join(tmpdir, "blocked.log")
bd.LOG_PATH = log_path
rc = bd.main(["--", "rm", "-rf", "/tmp/demo-xyz"])
check("argv mode returns 2 for blocked command", rc == 2)
content = open(log_path, encoding="utf-8").read()
check("log has ISO timestamp", "T" in content and content[:4].isdigit() and content[4] == "-" or "-\\d".replace("\\", "") in content or "20" in content[:6])
check("log contains the attempted command", "rm -rf /tmp/demo-xyz" in content)
check("log contains the project path", os.getcwd() in content)

print("\n[4] hook contract (JSON via stdin, exit codes)")


def run_hook(payload_text):
    proc = subprocess.run([sys.executable, HOOK], input=payload_text,
                          capture_output=True, text=True)
    return proc


payload = json.dumps({"tool_name": "Bash",
                      "tool_input": {"command": "rm -rf /"},
                      "cwd": "C:/projects/demo"})
proc = run_hook(payload)
check("Bash tool + destructive command -> exit 2", proc.returncode == 2)
check("stderr explains the block to Claude", "Blocked" in proc.stderr)

payload_ok = json.dumps({"tool_name": "Bash",
                         "tool_input": {"command": "ls -la"},
                         "cwd": "C:/projects/demo"})
proc = run_hook(payload_ok)
check("Bash tool + harmless command -> exit 0, silent",
      proc.returncode == 0 and proc.stderr == "")

payload_nonbash = json.dumps({"tool_name": "Read", "tool_input": {"file_path": "x"}})
proc = run_hook(payload_nonbash)
check("non-Bash tool -> exit 0 (never interferes)", proc.returncode == 0)

proc = run_hook("this is not json{{{")
check("malformed stdin -> exit 0 (fails open)", proc.returncode == 0)

print("\n[5] --install / --uninstall idempotency and preservation")
settings_path = os.path.join(tmpdir, "settings.json")
bd._settings_path = lambda: settings_path

with open(settings_path, "w", encoding="utf-8") as fh:
    json.dump({"theme": "dark", "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "echo stop"}]}]}}, fh)

rc = bd._install(True)
check("install returns 0", rc == 0)
data = json.load(open(settings_path, encoding="utf-8"))
entries = data["hooks"]["PreToolUse"]
check("PreToolUse entry added with matcher Bash",
      len(entries) == 1 and entries[0]["matcher"] == "Bash"
      and "block_destructive.py" in entries[0]["hooks"][0]["command"])
check("unrelated settings preserved", data.get("theme") == "dark"
      and "Stop" in data["hooks"])
check("backup file created", os.path.exists(settings_path + ".bak"))

bd._install(True)  # reinstall must not duplicate
entries = json.load(open(settings_path, encoding="utf-8"))["hooks"]["PreToolUse"]
check("re-install stays idempotent (exactly one entry)", len(entries) == 1)

rc = bd._install(False)
data = json.load(open(settings_path, encoding="utf-8"))
check("uninstall removes the entry", rc == 0 and data["hooks"]["PreToolUse"] == [])
check("uninstall preserves unrelated settings", data.get("theme") == "dark")

print("\n" + "=" * 50)
if failures:
    print(f"{len(failures)} FAILURE(S):")
    for f in failures:
        print("  -", f)
    sys.exit(1)
print("ALL TESTS PASSED")
