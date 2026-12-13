import json
from pathlib import Path
import tempfile
import unittest
import subprocess
import sys
from guard import inspect, process


class GuardTests(unittest.TestCase):
    def test_blocked(self):
        cases = ['rm -rf ./build', 'rm -r -f ./build', 'sudo /bin/rm --force --recursive /tmp/x',
                 'git push origin --force', 'git -C repo push -f origin main',
                 'git push origin +main:main', 'git push --force-with-lease origin main',
                 'sqlite3 db "DROP TABLE users;"', 'psql -c "TRUNCATE users"',
                 'sqlite3 db "DELETE FROM users;"',
                 'sqlite3 db "DELETE FROM users; SELECT 1 WHERE 1;"',
                 'sqlite3 db "DELETE FROM users /* WHERE safe */;"',
                 'sqlite3 db "DELETE FROM users RETURNING \'WHERE\';"',
                 'sqlite3 db "DELETE FROM users RETURNING (SELECT 1 WHERE 1);"',
                 'echo "DELETE FROM users" | sqlite3 db',
                 'bash -c "rm -rf build"', 'echo $(rm -rf build)',
                 'true\nrm -rf build', 'eval "$cmd"', 'echo "unterminated']
        for command in cases:
            with self.subTest(command=command):
                self.assertIsNotNone(inspect(command))

    def test_allowed(self):
        for command in ['ls -la', 'git status', 'git push origin main', 'rm file.txt',
                        'rm -r cache', 'rm -- -rf', 'python -m unittest',
                        'sqlite3 db "DELETE FROM users WHERE id=3;"',
                        'echo "DROP TABLE is dangerous"', 'printf "TRUNCATE"', 'echo rm -rf',
                        'git diff --stat', 'npm test', 'cat README.md']:
            with self.subTest(command=command):
                self.assertIsNone(inspect(command))

    def test_log_and_non_bash(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / 'blocked.log'
            self.assertEqual(process({'tool_name':'Read'}, log), (0, ''))
            self.assertFalse(log.exists())
            code, message = process({'tool_name':'Bash', 'cwd':'/example',
                                     'tool_input':{'command':'rm -rf x'}}, log)
            self.assertEqual(code, 2)
            row = json.loads(log.read_text(encoding='utf-8'))
            self.assertEqual(row['project_path'], '/example')
            self.assertEqual(row['command'], 'rm -rf x')
            self.assertIn('timestamp', row)

    def test_installer_preserves_settings_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            settings=root/'settings.json'
            settings.write_text(json.dumps({'permissions':{'deny':['Read(.env)']}}),encoding='utf-8')
            installer=Path(__file__).with_name('install.py')
            for _ in range(2):
                result=subprocess.run([sys.executable,str(installer),'--config-dir',tmp],capture_output=True,text=True)
                self.assertEqual(result.returncode,0,result.stderr)
            data=json.loads(settings.read_text(encoding='utf-8'))
            self.assertEqual(data['permissions']['deny'],['Read(.env)'])
            self.assertEqual(len(data['hooks']['PreToolUse']),1)
            self.assertTrue((root/'hooks/destructive_guard.py').exists())
            self.assertEqual(len(list(root.glob('settings.backup-*.json'))),2)


if __name__ == '__main__':
    unittest.main()
