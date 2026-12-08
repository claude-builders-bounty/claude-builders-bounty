#!/usr/bin/env python3
"""Test suite for generate-changelog skill."""

import sys
import subprocess
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))
from changelog import (
    get_last_tag,
    get_commits_since,
    categorize_commit,
    generate_changelog,
    run_cmd
)

# Use the existing test fixture repo
TEST_REPO = Path(__file__).parent / 'test_fixtures' / 'test_repo'


def test_get_last_tag():
    """Test getting the last tag."""
    tag = get_last_tag(TEST_REPO)
    assert tag == 'v1.1.0', f"Expected v1.1.0, got {tag}"
    print("✓ test_get_last_tag passed")


def test_get_commits_since():
    """Test getting commits since a tag."""
    commits = get_commits_since('v1.1.0', TEST_REPO)
    # After v1.1.0 there are 3 commits including cleanup
    assert len(commits) == 3, f"Expected 3 commits, got {len(commits)}: {[c['subject'] for c in commits]}"
    subjects = [c['subject'] for c in commits]
    assert 'feat: implement awesome feature' in subjects
    assert 'bug: patch security issue' in subjects
    print("✓ test_get_commits_since passed")


def test_categorize_commit():
    """Test commit categorization."""
    test_cases = [
        ("feat: add new feature", "", "Added"),
        ("feature: implement something", "", "Added"),
        ("add: create new module", "", "Added"),
        ("create: new thing", "", "Added"),
        ("implement: something", "", "Added"),
        ("introduce: new api", "", "Added"),
        ("fix: resolve bug", "", "Fixed"),
        ("bug: patch security hole", "", "Fixed"),
        ("patch: fix typo", "", "Fixed"),
        ("repair: broken thing", "", "Fixed"),
        ("resolve: issue", "", "Fixed"),
        ("refactor: improve code", "", "Changed"),
        ("update: modify behavior", "", "Changed"),
        ("modify: change something", "", "Changed"),
        ("improve: make better", "", "Changed"),
        ("adjust: tweak", "", "Changed"),
        ("change: something", "", "Changed"),
        ("migrate: to new system", "", "Changed"),  # conventional prefix 'migrate:' now handled
        ("docs: update readme", "", "Changed"),
        ("doc: fix typo", "", "Changed"),
        ("test: add unit tests", "", "Changed"),
        ("spec: add tests", "", "Changed"),
        ("chore: update deps", "", "Changed"),
        ("build: fix build", "", "Changed"),
        ("ci: update pipeline", "", "Changed"),
        ("style: format code", "", "Changed"),
        ("perf: optimize", "", "Changed"),
        ("remove: delete old code", "", "Removed"),
        ("delete: drop unused", "", "Removed"),
        ("drop: table", "", "Removed"),
        ("rm: file", "", "Removed"),
        ("deprecate: old api", "", "Removed"),
        ("random: unknown prefix", "", "Changed"),  # default
        ("unknown thing", "", "Changed"),  # default
    ]
    
    for subject, body, expected in test_cases:
        result = categorize_commit(subject, body)
        assert result == expected, f"'{subject}' -> {result}, expected {expected}"
    print("✓ test_categorize_commit passed")


def test_generate_changelog():
    """Test changelog generation."""
    commits = get_commits_since('v1.1.0', TEST_REPO)
    changelog = generate_changelog(commits, 'v1.1.0')
    
    # Check structure
    assert '# Changelog' in changelog
    assert '## [v1.1.0]' in changelog
    assert '### Added' in changelog
    assert '### Fixed' in changelog
    assert '### Changed' in changelog  # chore: cleanup test files
    assert 'feat: implement awesome feature' in changelog
    assert 'bug: patch security issue' in changelog
    assert 'chore: cleanup test files' in changelog
    print("✓ test_generate_changelog passed")


def test_full_integration():
    """Test full script execution."""
    script_path = Path(__file__).parent.parent / 'changelog.py'
    output_file = TEST_REPO / 'CHANGELOG_TEST.md'
    
    result = subprocess.run([
        sys.executable, str(script_path),
        '--repo', str(TEST_REPO),
        '--since', 'v1.1.0',
        '--output', 'CHANGELOG_TEST.md'
    ], capture_output=True, text=True)
    
    assert result.returncode == 0, f"Script failed: {result.stderr}"
    assert output_file.exists()
    
    content = output_file.read_text()
    assert '# Changelog' in content
    assert 'feat: implement awesome feature' in content
    assert 'bug: patch security issue' in content
    assert 'chore: cleanup test files' in content
    
    # Cleanup
    output_file.unlink()
    print("✓ test_full_integration passed")


def test_no_tags():
    """Test behavior with no tags - use a simple temp repo."""
    import tempfile
    import shutil
    import platform
    
    tmpdir = Path(tempfile.mkdtemp(prefix="changelog_notags_"))
    repo = tmpdir / "repo"
    repo.mkdir()
    run_cmd(['git', 'init'], cwd=repo)
    run_cmd(['git', 'config', 'user.email', 'test@test.com'], cwd=repo)
    run_cmd(['git', 'config', 'user.name', 'Test'], cwd=repo)
    
    (repo / "README.md").write_text("# Test")
    run_cmd(['git', 'add', '.'], cwd=repo)
    run_cmd(['git', 'commit', '-m', 'feat: initial commit'], cwd=repo)
    
    tag = get_last_tag(repo)
    assert tag is None, f"Expected no tag, got {tag}"
    
    commits = get_commits_since(None, repo)
    assert len(commits) == 1
    
    changelog = generate_changelog(commits, None)
    assert '[Unreleased]' in changelog
    
    # On Windows, git object files can be locked; ignore cleanup errors
    try:
        shutil.rmtree(tmpdir)
    except PermissionError:
        pass  # Windows file lock issue, ignore
    print("✓ test_no_tags passed")


def main():
    """Run all tests."""
    tests = [
        test_get_last_tag,
        test_get_commits_since,
        test_categorize_commit,
        test_generate_changelog,
        test_full_integration,
        test_no_tags,
    ]
    
    failed = []
    for test in tests:
        try:
            test()
        except Exception as e:
            print(f"✗ {test.__name__} FAILED: {e}")
            import traceback
            traceback.print_exc()
            failed.append(test.__name__)
    
    if failed:
        print(f"\n{len(failed)} test(s) failed: {', '.join(failed)}")
        return 1
    else:
        print(f"\n✓ All {len(tests)} tests passed!")
        return 0


if __name__ == '__main__':
    sys.exit(main())