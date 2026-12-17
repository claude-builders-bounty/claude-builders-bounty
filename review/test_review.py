import runpy, unittest, json
from types import SimpleNamespace
from unittest.mock import patch
r=runpy.run_path('claude-review')
url='https://github.com/example/project/pull/123'
sample="""diff --git a/view.js b/view.js
--- a/view.js
+++ b/view.js
@@ -5,2 +5,2 @@
 context
-old()
+JSON.parse(value)
"""
class Review(unittest.TestCase):
    def test_line(self):
        result=r['review'](sample)
        self.assertIn('view.js:6',result)
        self.assertIn('1 added and 1 removed',result)
        self.assertEqual(result.count('## '),4)
    def test_input(self):
        for u in [url+'?query',url.replace('github.com','github.com.invalid'),url.replace('123','-1')]:
            with self.assertRaises(ValueError): r['parse_url'](u)
        with self.assertRaises(ValueError):r['review']('No changes')
    def test_fetch(self):
        with patch.dict(r['fetch'].__globals__,{'urlopen':self.reply}):
            self.assertEqual(r['fetch'](url,None),sample)
    def reply(self,req,timeout):
        import io
        self.assertEqual(req.full_url,'https://api.github.com/repos/example/project/pulls/123')
        self.assertEqual(req.get_header('Accept'),'application/vnd.github.diff')
        return io.BytesIO(sample.encode())
    def test_agent_contract(self):
        draft=r['review'](sample)
        with patch('subprocess.run',return_value=SimpleNamespace(stdout=draft)) as cmd:
            self.assertEqual(r['agent'](sample,draft),draft)
            argv=cmd.call_args.args[0]
            self.assertEqual(argv[argv.index('--tools')+1],'')
            self.assertEqual(json.loads(cmd.call_args.kwargs['input'])['diff'],sample)
            cmd.return_value.stdout='unexpected'
            with self.assertRaises(ValueError):r['agent'](sample,draft)
    def test_no_match(self):
        self.assertTrue(r['review'](sample.replace('JSON.parse','parse')).endswith('Low'))
if __name__=='__main__':unittest.main()
