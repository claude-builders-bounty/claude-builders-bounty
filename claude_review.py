#!/usr/bin/env python3
"""claude-review: structured Markdown PR review from a PR URL.

Usage: claude-review --pr https://github.com/owner/repo/pull/123
LLM backend: OpenAI-compatible endpoint (env LLM_BASE, default http://127.0.0.1:8080/v1)
or `claude -p` if --use-claude is passed.
"""
import argparse, json, os, re, subprocess, sys, urllib.request

SYSTEM = ("You are a meticulous code reviewer. Reply in structured Markdown with exactly "
          "four sections: '## Summary' (2-3 sentences), '## Risks' (list), "
          "'## Suggestions' (list), '## Confidence: Low|Medium|High'.")

def gh_token():
    return os.environ.get("GH_TOKEN") or None

def api(url):
    req = urllib.request.Request(url, headers={"User-Agent": "claude-review",
                                               "Accept": "application/vnd.github+json"})
    tok = gh_token()
    if tok:
        req.add_header("Authorization", "Bearer " + tok)
    return json.load(urllib.request.urlopen(req, timeout=60))

def fetch_pr(url):
    m = re.match(r"https://github.com/([^/]+)/([^/]+)/pull/(\d+)", url)
    if not m:
        sys.exit("bad PR url")
    owner, repo, num = m.groups()
    pr = api(f"https://api.github.com/repos/{owner}/{repo}/pulls/{num}")
    diff = urllib.request.urlopen(urllib.request.Request(
        pr["diff_url"], headers={"User-Agent": "claude-review"}), timeout=60).read().decode()
    return pr, diff

def llm(prompt, use_claude):
    if use_claude:
        p = subprocess.run(["claude", "-p", prompt], capture_output=True, text=True, timeout=600)
        return p.stdout
    base = os.environ.get("LLM_BASE", "http://127.0.0.1:8080/v1")
    body = json.dumps({"model": os.environ.get("LLM_MODEL", "basalt"),
                       "messages": [{"role": "system", "content": SYSTEM},
                                    {"role": "user", "content": prompt}],
                       "max_tokens": 1200}).encode()
    r = urllib.request.Request(base + "/chat/completions", data=body,
                               headers={"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(r, timeout=600))["choices"][0]["message"]["content"]

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pr", required=True)
    ap.add_argument("--use-claude", action="store_true")
    ap.add_argument("--max-diff", type=int, default=60000)
    a = ap.parse_args()
    pr, diff = fetch_pr(a.pr)
    if len(diff) > a.max_diff:
        diff = diff[:a.max_diff] + "\n...[truncated]"
    prompt = f"PR title: {pr['title']}\nFiles: {pr['changed_files']}, +{pr['additions']}/-{pr['deletions']}\n\nDIFF:\n{diff}"
    print(llm(prompt, a.use_claude))

if __name__ == "__main__":
    main()