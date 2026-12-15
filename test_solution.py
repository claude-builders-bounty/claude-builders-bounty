import unittest
from solution import generate_claude_md

class TestClaudeMdTemplate(unittest.TestCase):
    def test_generation(self):
        content = generate_claude_md()
        self.assertIn("Next.js 15", content)
        self.assertIn("SQLite", content)
        self.assertIn("Folder Structure", content)

    def test_sections(self):
        content = generate_claude_md()
        self.assertIn("Stack & Versions", content)
        self.assertIn("SQL / Migration Conventions", content)
        self.assertIn("What We Don't Do", content)

    def test_non_empty(self):
        content = generate_claude_md()
        self.assertTrue(len(content) > 100)

if __name__ == '__main__':
    unittest.main()
