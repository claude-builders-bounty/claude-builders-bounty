#!/usr/bin/env python3
"""Tests for block_destructive_bash.py (run with pytest)."""
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile

spec = importlib.util.spec_from_file_location(
    "hook", os.path.join(os.path.dirname(__file__), "block_destructive_bash.py")
)
hook = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hook)


def run(payload):
    return hook.main_with_payload(payload) if hasattr(hook, "main_with_payload") else None


# We test the pure helpers directly.
def test_blocked_reason_rm_rf():
    assert hook.blocked_reason("rm -rf /") is not None
    assert hook.blocked_reason("rm -rf ./build") is not None
    assert hook.blocked_reason("sudo rm -rf /tmp/x") is not None


def test_blocked_reason_drop_table():
    assert hook.blocked_reason("psql -c 'DROP TABLE users;'") is not None


def test_blocked_reason_truncate():
    assert hook.blocked_reason("TRUNCATE TABLE logs") is not None


def test_blocked_reason_delete_from_without_where():
    assert hook.blocked_reason("DELETE FROM users") is not None


def test_allowed_delete_from_with_where():
    assert hook.blocked_reason("DELETE FROM users WHERE id = 5") is None


def test_blocked_reason_git_push_force():
    assert hook.blocked_reason("git push --force origin main") is not None
    assert hook.blocked_reason("git push origin main -f") is not None


def test_normal_commands_allowed():
    for cmd in ["ls -la", "git status", "pytest -q", "rm file.txt", "echo hello"]:
        assert hook.blocked_reason(cmd) is None, cmd


def test_end_to_end_blocks_and_logs():
    with tempfile.TemporaryDirectory() as d:
        log = os.path.join(d, "blocked.log")
        hook.LOG_PATH = log
        payload = {"tool_name": "Bash", "tool_input": {"command": "rm -rf /"}, "cwd": "/tmp/proj"}
        # simulate stdin
        old_stdin = sys.stdin
        sys.stdin = io.StringIO(json.dumps(payload))
        try:
            rc = hook.main()
        finally:
            sys.stdin = old_stdin
        assert rc == 2
        assert os.path.exists(log)
        content = open(log).read()
        assert "rm -rf" in content
        assert "/tmp/proj" in content


def test_end_to_end_allows_normal():
    payload = {"tool_name": "Bash", "tool_input": {"command": "ls"}, "cwd": "/tmp"}
    old_stdin = sys.stdin
    sys.stdin = io.StringIO(json.dumps(payload))
    try:
        rc = hook.main()
    finally:
        sys.stdin = old_stdin
    assert rc == 0


def test_non_bash_tool_allowed():
    payload = {"tool_name": "Read", "tool_input": {"file_path": "/x"}}
    old_stdin = sys.stdin
    sys.stdin = io.StringIO(json.dumps(payload))
    try:
        rc = hook.main()
    finally:
        sys.stdin = old_stdin
    assert rc == 0
