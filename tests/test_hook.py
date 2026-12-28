import json, subprocess, sys, tempfile
from pathlib import Path

HOOK = Path(__file__).resolve().parent.parent / "hooks" / "pre_tool_use.py"

def run_hook(payload, home: Path, raw_override=None):
    env = {"HOME": str(home), "PATH": "/usr/bin:/bin"}
    inp = raw_override if raw_override is not None else json.dumps(payload)
    return subprocess.run(
        [sys.executable, str(HOOK)],
        input=inp,
        text=True,
        capture_output=True,
        env=env,
    )

def main():
    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp)

        blocked_cmds = [
            "rm -rf /tmp/test",
            "rm -fr /var/tmp/x",
            "DROP TABLE users;",
            "git push --force origin main",
            "git push -f origin main",
            "TRUNCATE sessions;",
            "DELETE FROM users;",
            "ls -la && rm -rf /tmp/demo",
            "echo ok; DROP TABLE accounts;",
            "cat x | git push -f",
        ]
        for cmd in blocked_cmds:
            r = run_hook({"command": cmd, "project_path": "/repo"}, home)
            assert r.returncode == 2, f"Expected block (2) for: {cmd}, got {r.returncode}"
            assert "BLOCKED" in r.stderr, f"Missing BLOCKED stderr for: {cmd}"

        allowed_cmds = [
            "ls -la",
            "git status",
            "DELETE FROM users WHERE id = 1;",
            "pytest -q",
        ]
        for cmd in allowed_cmds:
            r = run_hook({"command": cmd, "project_path": "/repo"}, home)
            assert r.returncode == 0, f"Expected allow (0) for: {cmd}, got {r.returncode}"

        # Invalid JSON and empty payload must fail-open safely (exit 0)
        r_bad = run_hook(None, home, raw_override="{not-json")
        assert r_bad.returncode == 0
        r_empty = run_hook(None, home, raw_override="")
        assert r_empty.returncode == 0

        log_file = home / ".claude" / "hooks" / "blocked.log"
        assert log_file.exists(), "blocked.log was not created"
        lines = [ln for ln in log_file.read_text(encoding="utf-8").splitlines() if ln.strip()]
        assert len(lines) == len(blocked_cmds), f"Expected {len(blocked_cmds)} log entries, got {len(lines)}"
        for ln in lines:
            rec = json.loads(ln)
            for k in ("timestamp", "command", "project_path", "matched"):
                assert k in rec, f"Missing log key {k}"

    print(f"TESTS_OK ({len(blocked_cmds)} blocked, {len(allowed_cmds)} allowed, log verified)")

if __name__ == "__main__":
    main()
