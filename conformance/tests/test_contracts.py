"""Negative controls for CF-9 and CF-10."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from remediation import apply_json_patch
from aeoi_conformance import check_remediations
from domain_cases import EXCEPTIONS, fixtures
from error_coverage import inventory
from suite_identity import ROOT, load_cases
from method_cases import registered, variants, check_selection, check_rejection


class Patches(unittest.TestCase):
    def test_arrays_and_pointer(self):
        source = {"a/b": {"~": [1]}}
        result = apply_json_patch(source, [{"op": "add", "path": "/a~1b/~0/-", "value": 2},
                                           {"op": "replace", "path": "/a~1b/~0/0", "value": 3}])
        self.assertEqual(source, {"a/b": {"~": [1]}})
        self.assertEqual(result, {"a/b": {"~": [3, 2]}})

    def test_bad_operations(self):
        for op, path in [("replace", "/missing"), ("remove", "/x/-1"), ("add", "/x/3"),
                         ("add", "/x/01"), ("merge", "/x"), ("add", "/~2")]:
            with self.assertRaises((ValueError, IndexError, KeyError)):
                apply_json_patch({"x": [1]}, [{"op": op, "path": path, "value": 0}])

    def test_replay(self):
        class Valid:
            def is_valid(self, obj):
                return True
        def call(req):
            self.assertEqual(req, {"x": 1})
            return dict(operator=meta, status="error", error={"code": code}), True, None
        meta = dict(id="op", version="1")
        patch = [{"op": "replace", "path": "/x", "value": 1}]
        err = dict(code="E.VALIDATION.SHAPE", remediation=[dict(kind="modify_input", patch=patch)])
        for code, passed in [("E.VALIDATION.RANGE", False), ("E.INTERNAL.PANIC", False),
                             ("E.DOMAIN.SINGULAR", True)]:
            case = {"request": {"x": 0}}
            results = []
            check_remediations(lambda _, ok, detail: results.append(ok), case, {"error": err}, call,
                               dict(meta, errors=[code]), {"envelope": Valid()})
            self.assertEqual(results, [passed])
            self.assertEqual(case["request"], {"x": 0})

    def test_domain_cases(self):
        keys = [(op, code) for op, code, _ in fixtures()]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertTrue(set(keys).isdisjoint(EXCEPTIONS))
        repo = ROOT.parent
        cases, contracts, _ = load_cases(repo / "golden", repo / "examples", repo / "schemas")
        gaps = {(row["operator"], row["code"][9:]) for row in inventory(contracts, cases)
                if row["code"].startswith("E.DOMAIN.") and not row["expected"]}
        self.assertEqual(gaps, set(EXCEPTIONS))
        self.assertTrue(all(reason.strip() for reason in EXCEPTIONS.values()))


class Methods(unittest.TestCase):
    def setUp(self):
        self.alt = dict(method_id="two", backend=dict(routine="r2", library="b"))
        self.manifest = dict(receipt=dict(method_id="one", alternatives=[self.alt]),
                             backend=dict(routine="r1", library="a"))
        self.entries = registered(self.manifest)
        self.base = dict(_id="parent", operator="op", expected={}, request={"exec": {"request_id": "x"}})

    def test_every_case_every_method(self):
        failed = dict(_id="bad", operator="op", expected_error="E.VALIDATION.SHAPE", request={})
        rows = list(variants([self.base, failed], {"op": self.entries}))
        self.assertEqual(len({c["_id"] for c in rows}), 6)
        self.assertEqual({c["_negative"] for c in rows if "_negative" in c},
                         {"unregistered-require", "unsatisfiable"})
        for parent in ("bad", "parent"):
            self.assertEqual({c["_required"] for c in rows if c["_parent"] == parent and "_required" in c},
                             {"one", "two"})
        self.assertEqual(self.base["request"], {"exec": {"request_id": "x"}})
        self.alt["method_id"] = "one"
        with self.assertRaises(ValueError):
            registered(self.manifest)

    def test_alternative_receipt(self):
        case = next(c for c in variants([self.base], {"op": self.entries}) if c.get("_required") == "two")
        receipt = dict(method=dict(id="two", routine="r2"), method_selection=dict(used="two", policy={"require": ["two"]}))
        failures = []
        def add(name, ok, detail):
            if not ok:
                failures.append(name)
        check_selection(add, case, receipt, self.entries["two"])
        self.assertFalse(failures)
        receipt["method_selection"]["used"] = "one"
        receipt["method"]["routine"] = "r1"
        check_selection(add, case, receipt, self.entries["two"])
        self.assertEqual(len(failures), 2)
        check_rejection(add, {"details": {}}, self.manifest)
        self.assertEqual(len(failures), 4)


if __name__ == "__main__":
    unittest.main()
