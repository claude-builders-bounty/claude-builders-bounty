#!/usr/bin/env python3
"""Validate a project against the rules in CLAUDE.md.

Usage: python3 check-rules.py <project-dir>
Exit 0 = all rules pass, exit 1 = at least one rule fails.
Checks (rule numbers refer to CLAUDE.md):
  R1  migrations numbered 001, 002, ... sequentially, no gaps (§4.2)
  R2  no DROP TABLE / TRUNCATE in migrations (§4.4)
  R3  no SQL string interpolation: no ${...} inside prepare/exec/query (§4.5)
  R4  better-sqlite3 imported only in src/lib/db.ts (§2.3)
  R5  process.env read only in src/lib/env.ts (§8)
  R6  no SELECT * in source (§8)
  R7  no `: any` in TypeScript source (§8)
  R8  no console.log in src/ (§8)
  R9  CLAUDE.md exists at the project root (§10)
"""
import re
import sys
from pathlib import Path

FAILURES = []


def fail(rule: str, detail: str) -> None:
    FAILURES.append(f"{rule}: {detail}")


def check_migrations(root: Path) -> None:
    mig = root / "db" / "migrations"
    if not mig.is_dir():
        fail("R1", "db/migrations/ missing")
        return
    files = sorted(p.name for p in mig.glob("*.sql"))
    for i, name in enumerate(files, start=1):
        if not re.match(r"^\d{3}_[a-z0-9_]+\.sql$", name):
            fail("R1", f"bad migration filename: {name}")
        if int(name[:3]) != i:
            fail("R1", f"migration numbering gap: expected {i:03d}, got {name}")
    for name in files:
        text = (mig / name).read_text()
        if re.search(r"\bDROP\s+TABLE\b|\bTRUNCATE\b", text, re.I):
            fail("R2", f"DROP/TRUNCATE in migration {name}")


def check_source(root: Path) -> None:
    src = root / "src"
    if not src.is_dir():
        fail("R4", "src/ missing")
        return
    files = [p for p in src.rglob("*") if p.suffix in (".ts", ".tsx")]
    for p in files:
        text = p.read_text()
        rel = str(p.relative_to(root))
        # R3: template literal with ${} on a line that runs SQL
        for line in text.splitlines():
            if re.search(r"\b(prepare|exec|query|run|all|get)\s*\(", line) and "${" in line:
                fail("R3", f"possible SQL interpolation in {rel}: {line.strip()[:100]}")
        # R4: better-sqlite3 import outside db.ts
        if "better-sqlite3" in text and rel != "src/lib/db.ts":
            fail("R4", f"better-sqlite3 imported in {rel}")
        # R5: process.env outside env.ts
        if "process.env" in text and rel != "src/lib/env.ts":
            fail("R5", f"process.env read in {rel}")
        # R6: SELECT *
        if re.search(r"SELECT\s+\*", text, re.I):
            fail("R6", f"SELECT * in {rel}")
        # R7: : any
        if re.search(r":\s*any\b", text):
            fail("R7", f"`: any` in {rel}")
        # R8: console.log in src
        if "console.log" in text:
            fail("R8", f"console.log in {rel}")


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: python3 check-rules.py <project-dir>")
        return 2
    root = Path(sys.argv[1]).resolve()
    if not (root / "CLAUDE.md").is_file():
        fail("R9", "CLAUDE.md missing at project root")
    check_migrations(root)
    check_source(root)
    if FAILURES:
        print(f"FAIL: {len(FAILURES)} rule violation(s)")
        for f in FAILURES:
            print(f"  - {f}")
        return 1
    print("PASS: all CLAUDE.md rules satisfied")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
