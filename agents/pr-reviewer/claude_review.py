#!/usr/bin/env python3
"""claude-review — review a GitHub PR and emit a structured Markdown comment.

Usage:
    python claude_review.py --pr https://github.com/owner/repo/pull/123
    python claude_review.py --pr <url> --post          # post as PR comment
    python claude_review.py --pr <url> --out review.md # also write to file

Modes:
  * LLM mode (ANTHROPIC_API_KEY set): sends the PR title/body + unified diff
    to the Anthropic Messages API and asks for the structured review.
  * Heuristic mode (no key): deterministic offline analysis of the file
    list + patch stats (sensitive paths, missing tests, huge diffs, TODOs,
    lockfile/secrets noise). Same output template, Confidence forced to
    "Low" and labelled as heuristic — never dressed up as an LLM review.
    This mode is what the sample outputs in this PR were generated with.

Posting uses your `gh` login when available, else GITHUB_TOKEN via REST.
Only stdlib is required; `gh` is optional.
"""

import argparse
import json
import os
import re
import subprocess
import sys
import urllib.request
import urllib.error

API_BASE = "https://api.github.com"
ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
MODEL = os.environ.get("CLAUDE_MODEL", "claude-sonnet-4-20250514")
MAX_DIFF_CHARS = 60_000  # keep prompts bounded on huge PRs

TEMPLATE_HINT = """Respond with EXACTLY this Markdown structure and nothing else:

## Review Summary
<2-3 sentences summarising what the PR changes and why.>

### Identified Risks
- <risk, with file path where relevant>

### Improvement Suggestions
- <suggestion, with file path where relevant>

### Confidence
<Low|Medium|High> — <one sentence on why, e.g. diff size / test coverage visible / ambiguous intent>"""


# --------------------------------------------------------------------------
# GitHub access
# --------------------------------------------------------------------------

def parse_pr_url(url: str):
    m = re.match(r"https://github\.com/([^/]+)/([^/]+)/pull/(\d+)", url.strip())
    if not m:
        raise ValueError(f"not a GitHub PR URL: {url!r}")
    return m.group(1), m.group(2), int(m.group(3))


def _gh_ok() -> bool:
    try:
        return subprocess.run(["gh", "auth", "status"],
                              capture_output=True, timeout=10).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def gh_json(args):
    proc = subprocess.run(["gh"] + args, capture_output=True, text=True, timeout=60)
    if proc.returncode != 0:
        raise RuntimeError(f"gh {' '.join(args)} failed: {proc.stderr.strip()}")
    return json.loads(proc.stdout)


def rest_json(path: str, token: str = ""):
    req = urllib.request.Request(API_BASE + path,
                                 headers={"Accept": "application/vnd.github+json",
                                          "User-Agent": "claude-review"})
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def fetch_pr(owner: str, repo: str, number: int):
    """Return (pr_dict, files_list) via gh if logged in, else public REST."""
    if _gh_ok():
        pr = gh_json(["pr", "view", str(number), "--repo", f"{owner}/{repo}",
                      "--json", "title,body,author,additions,deletions,changedFiles,url"])
        pr["html_url"] = pr.pop("url")
        files = gh_json(["api", f"repos/{owner}/{repo}/pulls/{number}/files",
                         "--paginate"])
        return pr, files
    token = os.environ.get("GITHUB_TOKEN", "")
    pr = rest_json(f"/repos/{owner}/{repo}/pulls/{number}", token)
    files = rest_json(f"/repos/{owner}/{repo}/pulls/{number}/files?per_page=100", token)
    return pr, files


def build_diff(files, max_chars=MAX_DIFF_CHARS) -> str:
    parts, used = [], 0
    for f in files:
        header = f"\n--- {f.get('status','modified')} {f.get('filename','?')}"
        patch = f.get("patch", "(no patch available — binary or too large)")
        chunk = header + "\n" + patch
        if used + len(chunk) > max_chars:
            chunk = chunk[: max(0, max_chars - used)] + "\n[diff truncated]"
        parts.append(chunk)
        used += len(chunk)
        if used >= max_chars:
            break
    return "".join(parts)


# --------------------------------------------------------------------------
# Heuristic analysis (offline fallback)
# --------------------------------------------------------------------------

SENSITIVE = [
    (re.compile(r"(auth|session|token|secret|credential|password)", re.I),
     "touches authentication/secrets surface"),
    (re.compile(r"(migration|schema|alembic|drizzle/)", re.I),
     "touches database schema/migrations"),
    (re.compile(r"\.github/workflows/"), "modifies CI/CD workflows"),
    (re.compile(r"(package-lock|yarn\.lock|pnpm-lock|Cargo\.lock|go\.sum)"),
     "modifies a lockfile — verify dependency changes are intentional"),
    (re.compile(r"(\.env|id_rsa|\.pem$|\.key$)"), "touches env/keys files"),
]


def heuristic_review(pr, files) -> str:
    names = [f.get("filename", "") for f in files]
    adds = sum(f.get("additions", 0) for f in files)
    dels = sum(f.get("deletions", 0) for f in files)
    risks, suggestions = [], []

    for name in names:
        for rx, why in SENSITIVE:
            if rx.search(name):
                risks.append(f"`{name}` {why} — needs extra reviewer attention.")
                break

    has_tests = any(re.search(r"(test|spec)", n, re.I) for n in names)
    if not has_tests and (adds + dels) > 30:
        risks.append("No test files changed despite a non-trivial diff — "
                     "behaviour changes are unverified by automated tests.")
        suggestions.append("Add or update tests covering the changed behaviour.")

    if adds + dels > 800:
        risks.append(f"Large PR ({adds} additions / {dels} deletions across "
                     f"{len(files)} files) — high review burden, easy to hide defects.")
        suggestions.append("Consider splitting into smaller, separately reviewable PRs.")

    joined_patch = "\n".join(f.get("patch", "") for f in files)
    if re.search(r"\b(TODO|FIXME|XXX)\b", joined_patch):
        suggestions.append("Patch introduces or touches TODO/FIXME markers — "
                           "confirm each is tracked, not forgotten.")

    # Debug-output scan: added lines only, test files excluded, and lines
    # that explicitly write to stderr (CLI/hook output) are not flagged.
    debug_hit = False
    for f in files:
        if re.search(r"(test|spec)", f.get("filename", ""), re.I):
            continue
        for line in (f.get("patch", "") or "").splitlines():
            if not line.startswith("+") or line.startswith("+++"):
                continue
            if "stderr" in line:
                continue
            if re.search(r"console\.log|\bprint\(|pdb\.set_trace|debugger\b", line):
                debug_hit = True
    if debug_hit:
        suggestions.append("Debug output (`console.log`/`print`/debugger) appears "
                           "in added non-test code — remove before merge if unintentional.")

    if not risks:
        risks.append("No obvious high-risk areas detected by heuristic scan "
                     "(auth, schema, CI, lockfiles, missing tests).")
    if not suggestions:
        suggestions.append("No heuristic suggestions; a human/LLM pass is still recommended.")

    title = pr.get("title", "untitled PR")
    body = (pr.get("body") or "").strip()
    summary = (f"This PR — “{title}” — changes {len(files)} file(s) "
               f"(+{adds}/−{dels}). "
               f"{('PR description: ' + body[:200] + ('…' if len(body) > 200 else '')) if body else 'The PR has no description, so intent must be inferred from the diff.'}")
    risk_md = "\n".join(f"- {r}" for r in risks)
    sugg_md = "\n".join(f"- {s}" for s in suggestions)
    return (f"## Review Summary\n{summary}\n\n"
            f"### Identified Risks\n{risk_md}\n\n"
            f"### Improvement Suggestions\n{sugg_md}\n\n"
            f"### Confidence\nLow — heuristic (offline) analysis only; "
            f"no LLM pass was run. Treat risks as prompts for human review, "
            f"not verdicts.")


# --------------------------------------------------------------------------
# LLM mode
# --------------------------------------------------------------------------

def llm_review(pr, files, diff: str) -> str:
    key = os.environ["ANTHROPIC_API_KEY"]
    prompt = (
        f"Review this GitHub pull request.\n\n"
        f"TITLE: {pr.get('title','')}\nAUTHOR: {(pr.get('author') or {}).get('login') if isinstance(pr.get('author'), dict) else pr.get('user',{}).get('login','?')}\n"
        f"STATS: {pr.get('changedFiles', len(files))} files, "
        f"+{pr.get('additions','?')}/−{pr.get('deletions','?')}\n\n"
        f"DESCRIPTION:\n{(pr.get('body') or '(none)')[:4000]}\n\n"
        f"DIFF:{diff}\n\n{TEMPLATE_HINT}"
    )
    payload = json.dumps({
        "model": MODEL,
        "max_tokens": 1500,
        "messages": [{"role": "user", "content": prompt}],
    }).encode()
    req = urllib.request.Request(ANTHROPIC_URL, data=payload, method="POST",
                                 headers={"x-api-key": key,
                                          "anthropic-version": "2023-06-01",
                                          "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = json.load(resp)
    text = "".join(b.get("text", "") for b in data.get("content", [])
                   if b.get("type") == "text").strip()
    if not text:
        raise RuntimeError("empty response from Anthropic API")
    return text


def ensure_template(md: str) -> str:
    """Guarantee the four required sections exist, whatever the model did."""
    checks = [("## Review Summary", "## Review Summary"),
              ("### Identified Risks", "### Identified Risks"),
              ("### Improvement Suggestions", "### Improvement Suggestions"),
              ("### Confidence", "### Confidence")]
    missing = [label for pat, label in checks
               if not re.search(re.escape(pat), md, re.I)]
    if missing:
        md += "\n\n" + "\n\n".join(f"{m}\n- (missing from model output)" for m in missing)
    return md


# --------------------------------------------------------------------------
# Posting
# --------------------------------------------------------------------------

def post_comment(owner, repo, number, body_md) -> str:
    headed = ("<!-- claude-review -->\n"
              "Automated PR review generated by `claude-review`:\n\n" + body_md)
    if _gh_ok():
        proc = subprocess.run(
            ["gh", "pr", "comment", str(number), "--repo", f"{owner}/{repo}",
             "--body", headed],
            capture_output=True, text=True, timeout=60)
        if proc.returncode != 0:
            raise RuntimeError(f"gh pr comment failed: {proc.stderr.strip()}")
        return proc.stdout.strip()
    token = os.environ.get("GITHUB_TOKEN", "")
    if not token:
        raise RuntimeError("posting needs `gh` auth or GITHUB_TOKEN")
    req = urllib.request.Request(
        f"{API_BASE}/repos/{owner}/{repo}/issues/{number}/comments",
        data=json.dumps({"body": headed}).encode(), method="POST",
        headers={"Accept": "application/vnd.github+json",
                 "Authorization": f"Bearer {token}",
                 "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp).get("html_url", "")


# --------------------------------------------------------------------------

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="claude-review",
                                 description="Structured PR review as Markdown.")
    ap.add_argument("--pr", required=True, help="PR URL, e.g. https://github.com/o/r/pull/123")
    ap.add_argument("--post", action="store_true", help="post the review as a PR comment")
    ap.add_argument("--out", help="also write the Markdown review to this file")
    ap.add_argument("--no-llm", action="store_true", help="force heuristic mode")
    args = ap.parse_args(argv)

    try:
        owner, repo, number = parse_pr_url(args.pr)
    except ValueError as exc:
        print(f"claude-review: {exc}", file=sys.stderr)
        return 2

    pr, files = fetch_pr(owner, repo, number)
    diff = build_diff(files)

    if not args.no_llm and os.environ.get("ANTHROPIC_API_KEY"):
        try:
            review = ensure_template(llm_review(pr, files, diff))
        except Exception as exc:  # never leave the user with nothing
            print(f"claude-review: LLM call failed ({exc}); falling back to heuristic",
                  file=sys.stderr)
            review = heuristic_review(pr, files)
    else:
        review = heuristic_review(pr, files)

    header = f"<!-- PR: {args.pr} -->\n"
    output = header + review
    print(output)

    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(output + "\n")
    if args.post:
        url = post_comment(owner, repo, number, review)
        print(f"claude-review: posted comment: {url}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
