import os
from pathlib import Path
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).with_name('changelog.sh').resolve()


class ChangelogTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.repo = Path(temp.name)
        self.git('init', '-q')
        self.git('config', 'user.name', 'Test')
        self.git('config', 'user.email', 'test@example.invalid')
        self.commit('feat: initial')
        self.path = self.repo / 'CHANGELOG.md'

    def git(self, *args):
        return subprocess.check_output(['git', *args], cwd=self.repo, text=True).strip()

    def commit(self, subject):
        self.git('commit', '-q', '--allow-empty', '-m', subject)

    def generate(self, *args):
        return subprocess.run(['bash', str(SCRIPT), *args], cwd=self.repo,
                              capture_output=True, text=True)

    def test_tag_boundary_and_categories(self):
        self.git('tag', '-a', 'v1', '-m', 'Release')
        for subject in ['feat(cli)!: new', 'fix: crash', 'docs: explain', 'remove: legacy']:
            self.commit(subject)
        result = self.generate()
        self.assertEqual(result.returncode, 0, result.stderr)
        text = self.path.read_text()
        self.assertNotIn('initial', text)
        for heading, subject in [('Added', 'new'), ('Fixed', 'crash'),
                                 ('Changed', 'explain'), ('Removed', 'legacy')]:
            self.assertRegex(text, rf'### {heading}\n- .*{subject}')

    def test_preserves_notes_and_is_idempotent(self):
        notes = b'## [1.0]\r\n\r\nManual notes.\r\n'
        self.path.write_bytes(b'# Changelog\r\n\r\n' + notes)
        self.assertEqual(self.generate().returncode, 0)
        first = self.path.read_bytes()
        first_time = self.path.stat().st_mtime_ns
        self.assertTrue(first.endswith(notes))
        self.assertIn(b'initial', first)
        self.assertEqual(self.generate().returncode, 0)
        self.assertEqual(self.path.read_bytes(), first)
        self.assertEqual(self.path.stat().st_mtime_ns, first_time)
        self.commit('fix: follow-up')
        self.assertEqual(self.generate().returncode, 0)
        self.assertTrue(self.path.read_bytes().endswith(notes))
        self.assertEqual(self.path.read_text().count('## [Unreleased]'), 1)

    def test_manual_unreleased_refused_with_alternative_path(self):
        content = '# Changelog\n\n## [Unreleased]\n\nKeep this.\n'
        self.path.write_text(content)
        result = self.generate()
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.path.read_text(), content)
        self.assertEqual(self.generate('--output', 'OTHER.md').returncode, 0)

    def test_shallow_history_refused(self):
        clone_dir = tempfile.TemporaryDirectory()
        self.addCleanup(clone_dir.cleanup)
        self.git('clone', '-q', '--depth=1', self.repo.as_uri(), clone_dir.name)
        result = subprocess.run(['bash', str(SCRIPT)], cwd=clone_dir.name,
                                capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('shallow', result.stderr)
        self.assertFalse((Path(clone_dir.name) / self.path.name).exists())

    def test_no_commits_since_tag(self):
        self.git('tag', 'v1')
        self.assertEqual(self.generate().returncode, 0)
        self.assertIn('No new non-merge commits.', self.path.read_text())

    def test_existing_file_mode_preserved(self):
        self.path.write_text('# Changelog\n')
        os.chmod(self.path, 0o644)
        self.assertEqual(self.generate().returncode, 0)
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o644)
