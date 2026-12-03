#!/usr/bin/env python3
"""claude-review: review a GitHub PR and emit a structured Markdown comment.

CLI:  claude-review --pr https://github.com/owner/repo/pull/123
Also: claude-review --diff FILE (review a local unified diff; no network)

Behavior:
  - Fetches PR metadata + changed files via `gh api` (read-only) when `--pr`.
  - If a `claude` CLI is on PATH, asks Claude to produce the review; otherwise
    falls back to a deterministic structured review so output shape is stable.
  - Always prints Markdown with: Summary (2-3 sentences), Identified risks,
    Improvement suggestions, Confidence: Low|Medium|High.
  - Never mutates the PR; read-only. No secrets are read or echoed.

Standard library only.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys

RISK_PATTERNS = [
    (r"(?i)\b(password|secret|api[_-]?key|token|private[_-]?key|seed)\b", "secret/credential handling — ensure nothing sensitive is committed or logged"),
    (r"(?i)\b(drop\s+table|truncate|delete\s+from|alter\s+table)\b", "schema/data mutation — verify migration safety and backups"),
    (r"(?i)\b(exec|eval|shell|subprocess|os\.system|child_process)\b", "command execution — check injection / unsafe input"),
    (r"(?i)\bsql\b", "SQL — verify parameterized queries, no string interpolation"),
    (r"(?i)\b(TODO|FIXME|XXX|HACK)\b", "unfinished work marker"),
    (r"(?i)\b(any)\b\s*[;:=)]", "TypeScript `any` — weakens type safety"),
    (r"(?i)process\.env\.NEXT_PUBLIC", "secret exposed via NEXT_PUBLIC_*"),
]

TEST_HINTS = (".test.", ".spec.", "/tests/", "/test/", "__tests__", ".snap", "tests/", "test/")


class ReviewError(Exception):
    """Raised when a review cannot be produced."""


def run(cmd, timeout=60):
    """Run a command read-only; return (rc, stdout, stderr)."""
    try:
        p = subprocess.run(cmd, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=timeout)
    except (OSError, subprocess.SubprocessError) as exc:  # pragma: no cover
        return 1, "", str(exc)
    return p.returncode, p.stdout, p.stderr


def parse_pr_url(url):
    """Extract (owner, repo, number) from a PR URL."""
    m = re.search(r"github\.com[:/]([\w.-]+)/([\w.-]+?)/(?:pull|pulls)/(\d+)", url.strip())
    if not m:
        raise ReviewError(f"not a GitHub PR URL: {url}")
    return m.group(1), m.group(2), int(m.group(3))


def fetch_pr(owner, repo, number):
    """Fetch PR metadata + files via gh api (read-only)."""
    base = ["gh", "api", f"repos/{owner}/{repo}/pulls/{number}"]
    rc, out, err = run(base)
    if rc != 0:
        raise ReviewError(f"gh api pulls failed: {err.strip()[:200] or out.strip()[:200]}")
    meta = json.loads(out)
    rc, out, err = run(["gh", "api", f"repos/{owner}/{repo}/pulls/{number}/files", "--paginate"])
    files = json.loads(out) if rc == 0 and out.strip() else []
    return meta, files


def collect_diff_text(files):
    """Concatenate patches for analysis."""
    chunks = []
    for f in files:
        name = f.get("filename", "?")
        patch = f.get("patch", "")
        chunks.append(f"--- {name} (+{f.get('additions',0)}/-{f.get('deletions',0)}) ---\n{patch}")
    return "\n\n".join(chunks)


def deterministic_review(title, body, files, diff_text):
    """Build a structured review without a model (stable shape fallback)."""
    added = sum(int(f.get("additions", 0) or 0) for f in files)
    removed = sum(int(f.get("deletions", 0) or 0) for f in files)
    names = [f.get("filename", "?") for f in files]
    src = [n for n in names if not any(h in n for h in TEST_HINTS)]
    tests_changed = [n for n in names if any(h in n for h in TEST_HINTS)]

    # summary 2-3 sentences
    if names:
        summary = (
            f"This PR changes {len(names)} file(s) (+{added}/-{removed}): "
            + ", ".join(f"`{n}`" for n in names[:5]) + (" ..." if len(names) > 5 else "") + ". "
        )
    else:
        summary = "No file changes were returned for this PR. "
    if title:
        summary += f"Stated intent: {title.strip()}. "
    summary += ("Tests are updated." if tests_changed else "No test files changed.")

    # risks
    risks = []
    scan = diff_text + "\n" + (body or "")
    for pat, msg in RISK_PATTERNS:
        if re.search(pat, scan):
            if msg not in risks:
                risks.append(msg)
    if not tests_changed and src:
        risks.append("Source changed without test changes — add/adjust tests.")
    if not risks:
        risks.append("No obvious risk patterns detected by the deterministic scan; still review semantics manually.")

    # suggestions
    suggestions = []
    if not tests_changed:
        suggestions.append("Add or update unit/integration tests covering the change.")
    if any("README" in n.upper() for n in names) is False and len(names) > 0:
        suggestions.append("Update docs/README if behavior or API changed.")
    if removed > added * 3 and added >= 0:
        suggestions.append("Large deletion — confirm no still-needed code was removed.")
    if not suggestions:
        suggestions.append("Split unrelated changes; keep PR scoped; confirm formatting/lint passes.")

    # confidence
    if not names:
        confidence = "Low"
    elif tests_changed and len(names) <= 8 and not risks or (len(risks) <= 1 and tests_changed):
        confidence = "Medium"
    elif len(names) > 15 or any("secret" in r or "credential" in r for r in risks):
        confidence = "Low"
    else:
        confidence = "Medium"
    if tests_changed and len(risks) == 1 and risks[0].startswith("No obvious"):
        confidence = "High"

    return render_markdown(summary, risks, suggestions, confidence)


def render_markdown(summary, risks, suggestions, confidence):
    """Render the structured Markdown comment."""
    def bullets(items):
        items = items or ["None."]
        return "\n".join(f"- {i}" for i in items)
    return (
        "### Summary\n\n" + summary.strip() + "\n\n"
        "### Identified risks\n\n" + bullets(risks) + "\n\n"
        "### Improvement suggestions\n\n" + bullets(suggestions) + "\n\n"
        f"### Confidence score: {confidence}\n"
    )


def claude_review(prompt):
    """Use the `claude` CLI if available; return None on any failure."""
    exe = shutil.which("claude")
    if not exe:
        return None
    rc, out, err = run([exe, "--print", prompt], timeout=180)
    if rc != 0 or not out.strip():
        return None
    return out.strip()


def build_prompt(title, body, diff_text):
    return (
        "Review this pull request. Output ONLY Markdown with sections:\n"
        "### Summary (2-3 sentences)\n### Identified risks (list)\n"
        "### Improvement suggestions (list)\n### Confidence score: Low|Medium|High\n\n"
        f"Title: {title}\n\nDescription:\n{body or '(none)'}\n\nDiff:\n{diff_text[:20000]}"
    )


def review_pr(url):
    owner, repo, number = parse_pr_url(url)
    meta, files = fetch_pr(owner, repo, number)
    title = meta.get("title", "")
    body = meta.get("body") or ""
    diff_text = collect_diff_text(files)
    via = claude_review(build_prompt(title, body, diff_text))
    if via:
        return via
    return deterministic_review(title, body, files, diff_text)


def review_diff(path, title="(local diff)", body=""):
    with open(path, encoding="utf-8", errors="replace") as fh:
        diff_text = fh.read()
    # synthesize minimal files list for stats
    files = []
    cur = None
    for line in diff_text.splitlines():
        if line.startswith("+++ b/"):
            name = line[6:]
            if cur: files.append(cur)
            cur = {"filename": name, "additions": 0, "deletions": 0, "patch": ""}
        elif line.startswith("+++"):
            pass
        elif cur is not None:
            if line.startswith("+") and not line.startswith("+++"):
                cur["additions"] += 1
            elif line.startswith("-") and not line.startswith("---"):
                cur["deletions"] += 1
            cur["patch"] += line + "\n"
    if cur: files.append(cur)
    return deterministic_review(title, body, files, diff_text)


def main(argv=None):
    p = argparse.ArgumentParser(prog="claude-review", description="Review a GitHub PR, emit structured Markdown.")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--pr", help="GitHub PR URL: https://github.com/owner/repo/pull/123")
    g.add_argument("--diff", help="Path to a local unified diff file (no network)")
    args = p.parse_args(argv)
    try:
        if args.pr:
            sys.stdout.write(review_pr(args.pr) + "\n")
        else:
            sys.stdout.write(review_diff(args.diff) + "\n")
    except ReviewError as exc:
        print(f"claude-review: error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
