import tempfile
import unittest
from pathlib import Path
from changelog import category, generate, git


class ChangelogTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name)
        git(self.repo, 'init')
        git(self.repo, 'config', 'user.name', 'Local Test')
        git(self.repo, 'config', 'user.email', 'test@example.invalid')

    def commit(self, subject, body=''):
        git(self.repo, 'commit', '--allow-empty', '-m', subject, '-m', body)

    def test_since_tag_and_categories(self):
        self.commit('chore: initial')
        git(self.repo, 'tag', 'v1')
        for text in ['feat: search', 'fix(api): retry', 'refactor: layout', 'chore: remove legacy']:
            self.commit(text)
        result = generate(self.repo, day='2026-01-01')
        self.assertNotIn('chore: initial', result)
        for heading in ['Added', 'Fixed', 'Changed', 'Removed']:
            self.assertIn('### ' + heading, result)
        self.assertEqual(result.count('(`'), 4)

    def test_no_tag_multiline_unicode_and_breaking(self):
        self.commit('feat!: café [unsafe](url)', 'first line\n\nBREAKING CHANGE: migration needed')
        self.commit('fix: second')
        result = generate(self.repo)
        self.assertIn('**BREAKING**', result)
        self.assertIn('café \\[unsafe\\]', result)
        self.assertEqual(result.count('(`'), 2)

    def test_tag_at_head(self):
        self.commit('feat: initial')
        git(self.repo, 'tag', 'v1')
        self.assertEqual(generate(self.repo).count('No changes.'), 4)

    def test_empty_repo(self):
        with self.assertRaises(ValueError):
            generate(self.repo)

    def test_categories(self):
        for title, want in [('feat(core): hello', 'Added'), ('fix!: issue', 'Fixed'),
                            ('remove: thing', 'Removed'), ('docs: help', 'Changed')]:
            self.assertEqual(category(title), want)


if __name__ == '__main__':
    unittest.main()
