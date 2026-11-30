#!/usr/bin/env python3
"""
Generate a structured CHANGELOG.md from git history.
Usage: python changelog.py [--since TAG] [--output CHANGELOG.md]
"""

import subprocess
import sys
import re
from datetime import datetime
from pathlib import Path


def run_cmd(cmd, cwd=None):
    """Run a shell command and return stdout."""
    if isinstance(cmd, list):
        shell = False
    else:
        shell = True
    result = subprocess.run(cmd, shell=shell, capture_output=True, text=True, cwd=cwd)
    if result.returncode != 0:
        raise RuntimeError(f"Command failed: {cmd}\n{result.stderr}")
    return result.stdout.strip()


def get_last_tag():
    """Get the most recent git tag."""
    try:
        tags = run_cmd(['git', 'tag', '--sort=-v:refname']).splitlines()
        return tags[0] if tags else None
    except:
        return None


def get_commits_since(tag=None):
    """Get commits since the given tag (or all commits if no tag)."""
    if tag:
        cmd = ['git', 'log', f'{tag}..HEAD', '--pretty=format:%H|%s|%b|%an|%ad', '--date=short']
    else:
        cmd = ['git', 'log', '--pretty=format:%H|%s|%b|%an|%ad', '--date=short']
    output = run_cmd(cmd)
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


def categorize_commit(subject, body=""):
    """Categorize a commit based on conventional commit format or keywords."""
    text = (subject + " " + body).lower()
    
    # Conventional commit prefixes
    if re.match(r'^(feat|feature|add|create|implement|introduce)\b', subject, re.I):
        return 'Added'
    if re.match(r'^(fix|bug|patch|repair|resolve)\b', subject, re.I):
        return 'Fixed'
    if re.match(r'^(change|modify|update|refactor|improve|adjust)\b', subject, re.I):
        return 'Changed'
    if re.match(r'^(remove|delete|drop|rm)\b', subject, re.I):
        return 'Removed'
    if re.match(r'^(docs?|doc)\b', subject, re.I):
        return 'Changed'
    if re.match(r'^(test|spec)\b', subject, re.I):
        return 'Changed'
    if re.match(r'^(chore|build|ci|style|perf)\b', subject, re.I):
        return 'Changed'
    
    # Keywords in subject/body
    if any(kw in text for kw in ['add', 'new', 'create', 'implement', 'introduce', 'support for']):
        return 'Added'
    if any(kw in text for kw in ['fix', 'bug', 'patch', 'repair', 'resolve', 'correct']):
        return 'Fixed'
    if any(kw in text for kw in ['remove', 'delete', 'drop', 'deprecate']):
        return 'Removed'
    if any(kw in text for kw in ['change', 'modify', 'update', 'refactor', 'improve', 'adjust', 'migrate']):
        return 'Changed'
    
    return 'Changed'  # Default


def generate_changelog(commits, tag=None):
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


def main():
    import argparse
    parser = argparse.ArgumentParser(description='Generate CHANGELOG.md from git history')
    parser.add_argument('--since', help='Git tag to start from (default: last tag)')
    parser.add_argument('--output', default='CHANGELOG.md', help='Output file')
    parser.add_argument('--repo', default='.', help='Repository path')
    args = parser.parse_args()
    
    repo_path = Path(args.repo).resolve()
    
    # Get tag
    tag = args.since or get_last_tag()
    
    # Get commits
    commits = get_commits_since(tag)
    
    if not commits:
        print("No commits found since tag: " + (tag or "beginning"))
        sys.exit(1)
    
    # Generate changelog
    changelog = generate_changelog(commits, tag)
    
    # Write output
    output_path = repo_path / args.output
    output_path.write_text(changelog)
    
    print(f"Generated {output_path}")
    print(f"Processed {len(commits)} commits since {tag or 'beginning'}")
    print()
    print(changelog)


if __name__ == '__main__':
    main()