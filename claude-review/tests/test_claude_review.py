#!/usr/bin/env python3
"""Tests for claude-review internals: URL parsing, smart diff truncation,
output validation. Standard library only.

Run from anywhere:  python claude-review/tests/test_claude_review.py
"""
import importlib.machinery
import importlib.util
import os
import sys

TOOL_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                         "claude-review")


def load_tool():
    loader = importlib.machinery.SourceFileLoader("claude_review", TOOL_PATH)
    spec = importlib.util.spec_from_loader("claude_review", loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


mod = load_tool()

failures = []


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        failures.append(name)


# --- URL parsing -----------------------------------------------------------
check("full url", mod.parse_pr_reference("https://github.com/owner/repo/pull/123") == ("owner", "repo", 123))
check("url without scheme", mod.parse_pr_reference("github.com/owner/repo/pull/123") == ("owner", "repo", 123))
check("owner/repo#num", mod.parse_pr_reference("owner/repo#123") == ("owner", "repo", 123))
check("owner/repo/pull/num", mod.parse_pr_reference("owner/repo/pull/42") == ("owner", "repo", 42))
check("bare number with --repo", mod.parse_pr_reference("7", repo="owner/repo") == ("owner", "repo", 7))
try:
    mod.parse_pr_reference("7")
    check("bare number without --repo raises", False)
except ValueError:
    check("bare number without --repo raises", True)
try:
    mod.parse_pr_reference("hello world")
    check("garbage raises", False)
except ValueError:
    check("garbage raises", True)

# --- diff splitting and smart truncation ------------------------------------
sizes = ((1, 500), (2, 5000), (3, 9000), (4, 200))
diff = ""
for i, size in sizes:
    diff += (
        "diff --git a/file%d.py b/file%d.py\n"
        "index 1111111..2222222 100644\n"
        "--- a/file%d.py\n"
        "+++ b/file%d.py\n"
        "@@ -1,3 +1,%d @@\n" % (i, i, i, i, size)
    )
    diff += "".join("+line %d of file %d\n" % (j, i) for j in range(size))
files = [
    {"filename": "file%d.py" % i, "status": "modified",
     "additions": s, "deletions": 0, "changes": s}
    for i, s in sizes
]
meta = {
    "number": 1, "title": "synthetic", "state": "open",
    "user": {"login": "tester"}, "additions": 14700, "deletions": 0,
    "changed_files": 4, "body": "test body",
    "head": {"ref": "feature"}, "base": {"ref": "main", "repo": {"full_name": "owner/repo"}},
}
prompt = mod.build_prompt(meta, files, diff, total_budget=6000, per_file_budget=2000)
check("largest file first in the diff section",
      prompt.index("file3.py\n@@") < prompt.index("file2.py\n@@"))
check("priority order: file1 before file4, file4 omitted with reason",
      prompt.index("file1.py\n@@") < prompt.index("# Files not included")
      and "- file4.py (modified, +200/-0) - omitted" in prompt)
check("per-file truncation marker", "[this file's diff truncated at 2000 characters]" in prompt)
check("omitted files listed", "omitted: global size budget exhausted" in prompt)
check("included count reported", "Diff sections included: 3 of 4 changed files." in prompt)

# --- output validation -------------------------------------------------------
good = """## Summary of changes
Does things.

## Identified risks
- None identified.

## Improvement suggestions
- None.

**Confidence score:** High
"""
check("valid review passes", mod.validate_review(good) == [])
bad = "## Summary\nsome text\nconfidence: maybe"
missing = mod.validate_review(bad)
check("invalid review flags all sections",
      set(missing) == {"summary", "risks", "suggestions", "confidence"})

print()
if failures:
    print("%d FAILURES: %s" % (len(failures), failures))
    sys.exit(1)
print("all checks passed")

