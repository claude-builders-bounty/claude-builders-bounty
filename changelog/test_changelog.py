import os, shutil, subprocess, tempfile, unittest
from pathlib import Path

BASH = r"C:\Program Files\Git\bin\bash.exe" if os.name=="nt" else "bash"

class Changelog(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.out=self.root/"CHANGELOG.md"
        shutil.copy(Path(__file__).resolve().parents[1]/"changelog.sh",self.root)
        self.git("init","-q")
        self.commit("initial version")

    def git(self,*args):
        subprocess.run(["git","-c","user.name=Test","-c","user.email=test@example.invalid",
                        "-c","commit.gpgSign=false","-c","tag.gpgSign=false",*args],cwd=self.root,check=True)

    def commit(self,msg):
        self.git("commit","--allow-empty","-qm",msg)

    def generate(self,ok=True):
        p=subprocess.run([BASH,"changelog.sh"],cwd=self.root,capture_output=True)
        self.assertEqual(p.returncode==0,ok,p.stderr)
        return self.out.read_text(encoding="utf8")

    def test_categories(self):
        self.git("tag","v1")
        for msg in ["feat(ui): add button","fix: crash","docs: usage","remove obsolete API"]:
            self.commit(msg)
        text=self.generate()
        self.assertNotIn("initial version",text)
        for category,msg in zip(["Added","Fixed","Changed","Removed"],["feat(ui)","fix:","docs:","remove"]):
            self.assertIn("### "+category+"\n\n- "+msg,text)

    def test_preserve(self):
        self.out.write_text("## v0\nmanual notes\n")
        text=self.generate()
        self.assertIn("initial version",text)
        self.assertTrue(text.endswith("manual notes\n"))
        self.assertEqual(self.generate(),text)

    def test_empty(self):
        self.git("tag","v2")
        self.assertIn("No changes",self.generate())

    def test_protect(self):
        self.out.write_text("<!-- generated:begin -->\nmanual")
        self.assertTrue(self.generate(False).endswith("manual"))

    def test_markup(self):
        self.commit("fix: <test> [link](fake)")
        self.assertIn("&lt;test&gt; &#91;link&#93;",self.generate())
