"""Negative controls for requirement and evidence drift."""
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import trace_requirements as trace


class Traceability(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.doc = self.root / "spec-src.md"
        self.doc.write_text("### 3.3 Tests\n- R-1 MUST pass and MUST NOT fail\n"
                            "~~~\nMUST ignored\n~~~\n### 4.3 Receipts\n- R-1 MUST echo\n", encoding="utf-8")
        self.matrix = self.root / "matrix.tsv"
        self.rows = list(trace.requirements(self.root))
        self.data = "\t".join(trace.HEADER) + "\n" + "".join(
            f"{k}\t{d}\tmanual\tinspect output\n" for k, d, *_ in self.rows)
        self.matrix.write_text(self.data, encoding="utf-8")

    def test_scoped_and_counted(self):
        self.assertEqual(list(trace.load(self.rows, self.matrix)),
                         ["3.3/R-1/1", "3.3/R-1/2", "4.3/R-1/1"])

    def test_modified_or_missing(self):
        original = self.doc.read_text(encoding="utf-8")
        for changed in (original.replace("echo", "return"), original + "MUST add\n", original.split("### 4")[0]):
            self.doc.write_text(changed, encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "review required"):
                trace.load(list(trace.requirements(self.root)), self.matrix)

    def test_duplicate_missing_evidence(self):
        for text in (self.data + self.data.splitlines(True)[1],
                     self.data.replace("manual\tinspect output", "na\t"),
                     self.data.replace("manual\tinspect output", "auto\tREADME.md#missing-check-59")):
            self.matrix.write_text(text, encoding="utf-8")
            with self.assertRaises(ValueError):
                trace.load(self.rows, self.matrix)


if __name__ == "__main__":
    unittest.main()
