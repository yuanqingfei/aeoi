"""Regression tests for the bilingual specification build, isolated from the checkout."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


class SpecSync(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for path in ("scripts", "roadmap", "docs"):
            (self.root / path).mkdir()
        for path in ("CHANGELOG.md", "docs/reference-impl.md", "roadmap/open-questions.md",
                     "roadmap/design-notes.md", "roadmap/v1.md"):
            (self.root / path).touch()
        script = Path(__file__).with_name("build_spec.py")
        shutil.copyfile(script, self.root / "scripts/build_spec.py")
        self.zh = self.root / "spec-src.md"
        self.en = self.root / "spec-src.en.md"
        self.lock = self.root / "docs/spec-sync.json"
        self.fixture = '<a id="sec-2"></a>\n## 2. Test\n- M-1 Operators MUST NOT return `x` above 2.\n'
        self.zh.write_text(self.fixture.replace("Operators", "算子"), encoding="utf-8")
        self.en.write_text(self.fixture, encoding="utf-8")
        self.build("--sync")

    def build(self, *args, error=None):
        p = subprocess.run([sys.executable, "-I", "scripts/build_spec.py", *args], cwd=self.root,
                           capture_output=True, text=True)
        self.assertEqual(p.returncode, int(error is not None), p.stdout + p.stderr)
        if error:
            self.assertIn(error, p.stdout)

    def test_one_sided_edit(self):
        self.en.write_text(self.fixture.replace("Operators", "All operators"), encoding="utf-8")
        self.build(error="unreviewed")
        self.build("--sync", error="one edition changed")
        self.build("--sync", "--review-unchanged", "sec-2")
        self.build()

    def test_structural_drift(self):
        old = self.lock.read_bytes()
        for source, replacement, error in [
            ("MUST NOT", "MUST", "keywords"), ("2.", "3.", "numbers"),
            ("M-1", "N-1", "clauses"), ("`x`", "`y`", "code"),
            ("Test", "[Test](CHANGELOG.md)", "links"), ("sec-2", "sec-3", "anchors"),
            ("- M-1", "\n- M-1", "line counts"), ("Operators", "", "missing text")
        ]:
            with self.subTest(error=error):
                text = self.fixture.replace(source, replacement)
                if error == "missing text":
                    text = "\n".join(self.fixture.splitlines()[:-1]) + "\n\n"
                self.en.write_text(text, encoding="utf-8")
                self.build("--sync", "--review-unchanged", "sec-2", error=error)
                self.assertEqual(old, self.lock.read_bytes())

    def test_both_editions_require_review(self):
        for path in (self.zh, self.en):
            path.write_text(path.read_text(encoding="utf-8").replace("above 2", "above 7"), encoding="utf-8")
        self.build(error="unreviewed")
        self.build("--sync")
        self.build()
        for lang in ("", ".en"):
            self.assertIn("above 7", (self.root / f"spec-v0.4{lang}.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
