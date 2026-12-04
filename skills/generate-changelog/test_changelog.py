import subprocess, sys, os, tempfile, shutil

SCRIPT = os.path.join(os.path.dirname(__file__), "generate_changelog.py")


def make_repo():
    d = tempfile.mkdtemp()
    subprocess.run(["git", "init", "-q"], cwd=d, check=True)
    subprocess.run(["git", "config", "user.email", "t@t.com"], cwd=d, check=True)
    subprocess.run(["git", "config", "user.name", "t"], cwd=d, check=True)
    def commit(msg):
        with open(os.path.join(d, "f.txt"), "a") as fh:
            fh.write(msg + "\n")
        subprocess.run(["git", "add", "."], cwd=d, check=True)
        subprocess.run(["git", "commit", "-q", "-m", msg], cwd=d, check=True)
    commit("feat: add login")
    commit("fix: handle null user")
    commit("chore: bump deps")
    commit("remove: old api")
    return d


def test_generates_changelog():
    d = make_repo()
    out = os.path.join(d, "CHANGELOG.md")
    subprocess.run([sys.executable, SCRIPT, "-o", out], cwd=d, check=True)
    text = open(out).read()
    assert "### Added" in text
    assert "add login" in text
    assert "### Fixed" in text
    assert "handle null user" in text
    assert "### Changed" in text
    assert "### Removed" in text
    assert "old api" in text


def test_since_tag():
    d = make_repo()
    # tag at first commit
    commits = subprocess.check_output(["git", "rev-list", "--reverse", "HEAD"], cwd=d, text=True).split()
    subprocess.run(["git", "tag", "v1.0", commits[0]], cwd=d, check=True)
    out = os.path.join(d, "CHANGELOG.md")
    subprocess.run([sys.executable, SCRIPT, "-o", out], cwd=d, check=True)
    text = open(out).read()
    assert "v1.0" in text
    # first commit excluded
    assert "add login" not in text
