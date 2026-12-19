"""Regression checks for CF-11. Run with python3 -I."""
from pathlib import Path
import json
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import suite_identity as si  # noqa: E402


class Identity(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.store = self.root / "golden/ref/op/1"
        self.op = self.root / "examples/op"
        self.schemas = self.root / "schemas"
        for path in (self.store, self.op, self.schemas):
            path.mkdir(parents=True)
        self.a = self.store / "same_prefix_1.json"
        self.b = self.store / "same_prefix_2.json"
        for n, path in enumerate((self.a, self.b)):
            path.write_text(json.dumps(dict(operator="op", operator_version="1",
                                            case_family="same", request={"x": n})))
        (self.root / "reference_versions.json").write_text('{"op":{"version":"2","stores":["ref/1"]}}')
        (self.op / "manifest.json").write_text('{"id":"op","version":"2"}')
        (self.op / "parity.yaml").write_text('golden_store: "golden/ref/op/1/*.json"\n')
        for path in (self.schemas / "envelope.schema.json", self.op / "input.schema.json",
                     self.op / "output.schema.json"):
            path.write_text("{}")
        (self.root / "runner.py").write_text("LIMIT = 3\n")

    def load(self):
        return si.load_cases(self.root / "golden", self.op.parent, self.schemas, root=self.root)

    def test_id_stability_and_uniqueness(self):
        (a, b), _, before = self.load()
        self.assertNotEqual(a["_id"], b["_id"])
        self.assertNotEqual(si.derived_id("defaults", a, "x", "add", 0),
                            si.derived_id("defaults", b, "x", "add", 0))
        self.a.write_text(json.dumps(si.read(self.a), sort_keys=True, indent=2))
        self.assertEqual(before, self.load()[2])
        self.a.rename(self.store / "renamed.json")
        self.assertIn(a["_id"], [c["_id"] for c in self.load()[0]])
        with self.assertRaisesRegex(ValueError, "duplicate"):
            si.unique([{"case_id": "x"}] * 2)

    def test_bad_metadata_and_duplicates(self):
        for path, value, message in (
            (self.a, self.b.read_text(), "duplicate"),
            (self.a, self.a.read_text().replace('"1"', '"3"'), "reference version"),
            (self.op / "manifest.json", '{"id":"op","version":"3"}', "compatibility"),
            (self.op / "parity.yaml", "# golden_store: golden/ref/op/1/*.json", "golden_store"),
        ):
            saved = path.read_text()
            path.write_text(value)
            with self.assertRaisesRegex(ValueError, message):
                self.load()
            path.write_text(saved)

    def test_component_sensitivity(self):
        before = self.load()[2]
        for path, text, component in (
            (self.a, self.a.read_text().replace('"x": 0', '"x": 10'), "dataset_hash"),
            (self.op / "input.schema.json", '{"default":2}', "schema_hash"),
            (self.schemas / "envelope.schema.json", '{"type":"object"}', "schema_hash"),
            (self.root / "runner.py", "LIMIT = 4", "rules_hash"),
            (self.op / "parity.yaml", 'golden_store: "golden/ref/op/1/*.json"\nrtol: 1e-5', "rules_hash"),
        ):
            saved = path.read_text()
            path.write_text(text)
            after = self.load()[2]
            self.assertNotEqual(before[component], after[component])
            self.assertNotEqual(before["suite_hash"], after["suite_hash"])
            path.write_text(saved)

    def test_repository(self):
        repo = si.ROOT.parent
        _, manifests, _ = si.load_cases(repo / "golden", repo / "examples", repo / "schemas")
        self.assertEqual(set(manifests), {p.parent.name for p in (repo / "examples").glob("*/manifest.json")})


if __name__ == "__main__":
    unittest.main()
