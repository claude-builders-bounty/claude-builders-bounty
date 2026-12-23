#!/usr/bin/env python3
"""Claude Code PR Review Agent — Dealz HQ
Fetches a GitHub PR diff and produces a structured Markdown review.
Zero external dependencies (Python standard library only).

Usage:
    python3 claude_review.py --pr https://github.com/owner/repo/pull/123
    python3 claude_review.py --pr https://github.com/owner/repo/pull/123 --output review.md
    python3 claude_review.py --pr https://github.com/owner/repo/pull/123 --dry-run
"""

import argparse
import json
import os
import re
import sys
import urllib.request
import urllib.error


def parse_pr_url(url):
    m = re.match(r'https://github\.com/([^/]+)/([^/]+)/pull/(\d+)', url)
    if not m:
        raise ValueError(f'Invalid PR URL: {url}')
    return m.group(1), m.group(2), int(m.group(3))


def fetch_pr(owner, repo, number):
    api = f'https://api.github.com/repos/{owner}/{repo}/pulls/{number}'
    req = urllib.request.Request(api, headers={
        'Accept': 'application/vnd.github.v3+json',
        'User-Agent': 'DealzHQ-PR-Reviewer/1.0'
    })
    with urllib.request.urlopen(req) as resp:
        return json.loads(resp.read().decode())


def fetch_diff(owner, repo, number):
    url = f'https://github.com/{owner}/{repo}/pull/{number}.diff'
    req = urllib.request.Request(url, headers={'User-Agent': 'DealzHQ-PR-Reviewer/1.0'})
    with urllib.request.urlopen(req) as resp:
        return resp.read().decode()


def analyze_diff(diff_text, pr_meta):
    files = []
    current_file = None
    added_lines = []
    removed_lines = []

    for line in diff_text.splitlines():
        if line.startswith('diff --git'):
            if current_file:
                files.append({'file': current_file, 'added': added_lines, 'removed': removed_lines})
            current_file = line.split(' b/')[-1] if ' b/' in line else None
            added_lines = []
            removed_lines = []
        elif line.startswith('+++') or line.startswith('---'):
            continue
        elif line.startswith('+') and not line.startswith('+++'):
            added_lines.append(line[1:])
        elif line.startswith('-') and not line.startswith('---'):
            removed_lines.append(line[1:])

    if current_file:
        files.append({'file': current_file, 'added': added_lines, 'removed': removed_lines})

    total_added = sum(len(f['added']) for f in files)
    total_removed = sum(len(f['removed']) for f in files)

    # Identify risks
    risks = []
    for f in files:
        for line in f['added']:
            low = line.lower()
            if 'eval(' in low or 'exec(' in low:
                risks.append(f"Potential code injection in {f['file']}: eval/exec usage")
            if 'password' in low or 'secret' in low or 'token' in low:
                risks.append(f"Potential secret exposure in {f['file']}")
            if 'todo' in low or 'fixme' in low:
                risks.append(f"Unresolved TODO/FIXME in {f['file']}")
            if 'console.log' in low or 'print(' in low:
                risks.append(f"Debug statement left in {f['file']}")

    # Deduplicate risks
    seen = set()
    unique_risks = []
    for r in risks:
        if r not in seen:
            seen.add(r)
            unique_risks.append(r)

    if not unique_risks:
        unique_risks.append("No obvious risks detected in the diff.")

    # Improvement suggestions
    suggestions = []
    if total_added > 500:
        suggestions.append("Consider breaking this PR into smaller, focused changes.")
    if not any('test' in f['file'].lower() for f in files):
        suggestions.append("No test files modified. Consider adding tests for new functionality.")
    if len(files) > 10:
        suggestions.append("Large number of files changed. Verify all changes are related.")
    if total_removed == 0 and total_added > 0:
        suggestions.append("Only additions detected. Ensure no dead code was left behind.")
    if not suggestions:
        suggestions.append("Code structure looks reasonable. Consider adding inline documentation.")

    # Confidence score
    if len(unique_risks) <= 1 and total_added < 200:
        confidence = 'High'
    elif len(unique_risks) <= 3:
        confidence = 'Medium'
    else:
        confidence = 'Low'

    summary = (
        f"This PR modifies {len(files)} file(s) with {total_added} additions and {total_removed} deletions. "
        f"{'The changes appear focused and well-scoped.' if len(files) < 5 else 'The PR touches multiple files — review carefully.'} "
        f"{'No significant risks were identified.' if len(unique_risks) <= 1 else f'{len(unique_risks)} potential risk(s) identified.'}"
    )

    return {
        'summary': summary,
        'risks': unique_risks,
        'suggestions': suggestions,
        'confidence': confidence,
        'files_changed': len(files),
        'additions': total_added,
        'deletions': total_removed
    }


def format_review(pr_meta, analysis):
    lines = []
    lines.append(f"# PR Review: {pr_meta.get('title', 'Untitled')}")
    lines.append('')
    lines.append(f"**PR:** #{pr_meta.get('number')} | **Author:** {pr_meta.get('user', {}).get('login', 'unknown')}")
    lines.append(f"**Base:** {pr_meta.get('base', {}).get('ref', '?')} ← **Head:** {pr_meta.get('head', {}).get('ref', '?')}")
    lines.append('')
    lines.append('## Summary')
    lines.append(analysis['summary'])
    lines.append('')
    lines.append('## Identified Risks')
    for r in analysis['risks']:
        lines.append(f"- {r}")
    lines.append('')
    lines.append('## Improvement Suggestions')
    for s in analysis['suggestions']:
        lines.append(f"- {s}")
    lines.append('')
    lines.append('## Confidence Score')
    lines.append(f"**{analysis['confidence']}**")
    lines.append('')
    lines.append('---')
    lines.append(f"*Files changed: {analysis['files_changed']} | Additions: +{analysis['additions']} | Deletions: -{analysis['deletions']}*")
    lines.append('*Generated by Dealz HQ PR Review Agent*')
    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser(description='Claude Code PR Review Agent')
    parser.add_argument('--pr', required=True, help='GitHub PR URL')
    parser.add_argument('--output', help='Output file path (default: stdout)')
    parser.add_argument('--dry-run', action='store_true', help='Fetch PR but do not generate review')
    args = parser.parse_args()

    owner, repo, number = parse_pr_url(args.pr)

    try:
        pr_meta = fetch_pr(owner, repo, number)
    except urllib.error.HTTPError as e:
        print(f'Error fetching PR: {e.code} {e.reason}', file=sys.stderr)
        sys.exit(1)

    if args.dry_run:
        print(f'PR #{number}: {pr_meta.get("title")}')
        print(f'Author: {pr_meta.get("user", {}).get("login")}')
        print(f'Files: {pr_meta.get("changed_files", "?")}')
        print('Dry run complete.')
        return

    try:
        diff = fetch_diff(owner, repo, number)
    except urllib.error.HTTPError as e:
        print(f'Error fetching diff: {e.code} {e.reason}', file=sys.stderr)
        sys.exit(1)

    analysis = analyze_diff(diff, pr_meta)
    review = format_review(pr_meta, analysis)

    if args.output:
        with open(args.output, 'w') as f:
            f.write(review)
        print(f'Review written to {args.output}')
    else:
        print(review)


if __name__ == '__main__':
    main()
