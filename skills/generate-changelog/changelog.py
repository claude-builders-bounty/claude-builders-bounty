#!/usr/bin/env python3
"""
Generate a structured CHANGELOG.md from git history.
Usage: python changelog.py [--since TAG] [--output CHANGELOG.md] [--repo PATH]
"""

import subprocess
import sys
import re
import argparse
from datetime import datetime
from pathlib import Path
from typing import Optional, List, Dict, Any


def run_cmd(cmd: List[str], cwd: Optional[Path] = None) -> str:
    """Run a shell command and return stdout."""
    result = subprocess.run(cmd, capture_output=True, text=True, cwd=cwd)
    if result.returncode != 0:
        raise RuntimeError(f"Command failed: {' '.join(cmd)}\n{result.stderr}")
    return result.stdout.strip()


def get_last_tag(cwd: Path) -> Optional[str]:
    """Get the most recent git tag (semver-aware)."""
    try:
        tags = run_cmd(['git', 'tag', '--sort=-v:refname'], cwd=cwd).splitlines()
        return tags[0] if tags else None
    except:
        return None


def get_commits_since(tag: Optional[str], cwd: Path) -> List[Dict[str, str]]:
    """Get commits since the given tag (or all commits if no tag)."""
    if tag:
        cmd = ['git', 'log', f'{tag}..HEAD', '--pretty=format:%H|%s|%b|%an|%ad', '--date=short']
    else:
        cmd = ['git', 'log', '--pretty=format:%H|%s|%b|%an|%ad', '--date=short']
    output = run_cmd(cmd, cwd=cwd)
    if not output:
        return []

    commits = []
    for line in output.splitlines():
        parts = line.split('|', 4)
        if len(parts) >= 5:
            commits.append({
                'hash': parts[0][:7],
                'subject': parts[1],
                'body': parts[2],
                'author': parts[3],
                'date': parts[4]
            })
    return commits


def categorize_commit(subject: str, body: str = "") -> str:
    """Categorize a commit based on conventional commit format or keywords."""
    text = (subject + " " + body).lower()
    subject_lower = subject.lower()

    # Conventional commit prefixes (exact match at start with word boundary)
    # Order matters: more specific first
    if re.match(r'^(feat|feature|add|create|implement|introduce)\b', subject, re.I):
        return 'Added'
    if re.match(r'^(fix|bug|repair|resolve)\b', subject, re.I):
        return 'Fixed'
    if re.match(r'^(patch)\b', subject, re.I):
        return 'Fixed'
    if re.match(r'^(change|modify|update|refactor|improve|adjust|migrate)\b', subject, re.I):
        return 'Changed'
    if re.match(r'^(remove|delete|drop|rm|deprecate)\b', subject, re.I):
        return 'Removed'
    if re.match(r'^(docs?|doc)\b', subject, re.I):
        return 'Changed'
    if re.match(r'^(test|spec)\b', subject, re.I):
        return 'Changed'
    if re.match(r'^(chore|build|ci|style|perf)\b', subject, re.I):
        return 'Changed'

    # Keywords in subject/body (broader match) - check whole words
    # Note: "new" removed from added_keywords to avoid false positives like "new system"
    added_keywords = ['add', 'create', 'implement', 'introduce', 'support for']
    fixed_keywords = ['fix', 'bug', 'repair', 'resolve', 'correct']
    removed_keywords = ['remove', 'delete', 'drop', 'deprecate']
    changed_keywords = ['change', 'modify', 'update', 'refactor', 'improve', 'adjust', 'migrate']

    # Check for whole word matches to avoid false positives
    import re as regex
    def has_whole_word(text, keywords):
        for kw in keywords:
            if regex.search(r'\b' + regex.escape(kw) + r'\b', text):
                return True
        return False

    if has_whole_word(text, added_keywords):
        return 'Added'
    if has_whole_word(text, fixed_keywords):
        return 'Fixed'
    if has_whole_word(text, removed_keywords):
        return 'Removed'
    if has_whole_word(text, changed_keywords):
        return 'Changed'

    return 'Changed'  # Default fallback


def generate_changelog(commits: List[Dict[str, str]], tag: Optional[str] = None) -> str:
    """Generate CHANGELOG.md content from commits."""
    categories = {
        'Added': [],
        'Fixed': [],
        'Changed': [],
        'Removed': []
    }

    for commit in commits:
        cat = categorize_commit(commit['subject'], commit['body'])
        categories[cat].append(commit)

    # Build output
    lines = []
    lines.append("# Changelog")
    lines.append("")

    if tag:
        lines.append(f"## [{tag}] - {datetime.now().strftime('%Y-%m-%d')}")
    else:
        lines.append(f"## [Unreleased] - {datetime.now().strftime('%Y-%m-%d')}")
    lines.append("")

    for cat in ['Added', 'Fixed', 'Changed', 'Removed']:
        items = categories[cat]
        if items:
            lines.append(f"### {cat}")
            for c in items:
                lines.append(f"- {c['subject']} ({c['hash']})")
            lines.append("")

    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description='Generate CHANGELOG.md from git history')
    parser.add_argument('--since', help='Git tag to start from (default: last tag)')
    parser.add_argument('--output', default='CHANGELOG.md', help='Output file')
    parser.add_argument('--repo', default='.', help='Repository path')
    args = parser.parse_args()

    repo_path = Path(args.repo).resolve()

    # Verify it's a git repo
    if not (repo_path / '.git').exists():
        print(f"Error: {repo_path} is not a git repository", file=sys.stderr)
        return 1

    # Get tag
    tag = args.since or get_last_tag(repo_path)

    # Get commits
    commits = get_commits_since(tag, repo_path)

    if not commits:
        print(f"No commits found since tag: {tag or 'beginning'}", file=sys.stderr)
        return 1

    # Generate changelog
    changelog = generate_changelog(commits, tag)

    # Write output
    output_path = repo_path / args.output
    output_path.write_text(changelog)

    print(f"Generated {output_path}")
    print(f"Processed {len(commits)} commits since {tag or 'beginning'}")
    print()
    print(changelog)

    return 0


if __name__ == '__main__':
    sys.exit(main())