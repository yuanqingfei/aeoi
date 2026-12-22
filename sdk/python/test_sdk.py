#!/usr/bin/env python3
"""Check the SDK's example server against the published schemas and clauses.

The point of these tests is that the SDK is checked the same way a third party's server would
be: the manifests and envelopes it produces are validated against `schemas/*.schema.json` from
this repository, not against the SDK's own idea of the shapes.

    python3 -I sdk/python/test_sdk.py
"""
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SERVER = ROOT / "sdk/python/examples/server.py"
sys.path.insert(0, str(ROOT / "sdk/python"))

from jsonschema import Draft202012Validator  # noqa: E402
from referencing import Registry, Resource  # noqa: E402

SOLVE = {"name": "demo_linalg_solve2",
         "arguments": {"A": {"dtype": "f64", "shape": [2, 2], "data": [4, 7, 2, 6]},
                       "b": {"dtype": "f64", "shape": [2], "data": [1, 1]}}}


def schemas():
    reg = Registry()
    for name in ("common", "envelope", "error", "manifest"):
        doc = json.loads((ROOT / f"schemas/{name}.schema.json").read_text(encoding="utf-8"))
        reg = reg.with_resource(doc.get("$id", f"{name}.schema.json"), Resource.from_contents(doc))
    env = json.loads((ROOT / "schemas/envelope.schema.json").read_text(encoding="utf-8"))
    man = json.loads((ROOT / "schemas/manifest.schema.json").read_text(encoding="utf-8"))
    return Draft202012Validator(env, registry=reg), Draft202012Validator(man, registry=reg)


def ask(*requests):
    """Send JSON-RPC requests to the example server and return the replies by id."""
    lines = "\n".join(json.dumps(r) for r in requests) + "\n"
    out = subprocess.run([sys.executable, str(SERVER)], input=lines, capture_output=True,
                         text=True, timeout=120)
    if out.returncode != 0:
        raise AssertionError(f"server exited {out.returncode}: {out.stderr[-500:]}")
    return {json.loads(line)["id"]: json.loads(line) for line in out.stdout.strip().split("\n")}


def call(mid, name, arguments):
    return {"jsonrpc": "2.0", "id": mid, "method": "tools/call",
            "params": {"name": name, "arguments": arguments}}


class SdkConformance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.env_v, cls.man_v = schemas()

    def assertValid(self, validator, instance, what):
        errors = sorted(validator.iter_errors(instance), key=lambda e: list(e.absolute_path))
        if errors:
            first = errors[0]
            self.fail(f"{what}: {len(errors)} schema error(s); first at "
                      f"/{'/'.join(map(str, first.absolute_path))}: {first.message[:300]}")

    def test_manifests_validate(self):
        replies = ask({"jsonrpc": "2.0", "id": 1, "method": "resources/list"},
                      {"jsonrpc": "2.0", "id": 2, "method": "resources/read",
                       "params": {"uri": "aeoi://operators/demo.linalg.solve2/0.1.0/manifest"}},
                      {"jsonrpc": "2.0", "id": 3, "method": "resources/read",
                       "params": {"uri": "aeoi://operators/demo.vector.scale/0.1.0/manifest"}})
        uris = {r["uri"] for r in replies[1]["result"]["resources"]}
        self.assertIn("aeoi://capabilities", uris, "NG-9: the declaration is discoverable")
        for mid in (2, 3):
            manifest = json.loads(replies[mid]["result"]["contents"][0]["text"])
            self.assertValid(self.man_v, manifest, f"manifest {manifest['id']}")
            self.assertFalse(manifest["receipt"]["method_id"].startswith("aeoi:"),
                             "MS-2: the aeoi: prefix belongs to the reference implementation")

    def test_success_and_error_envelopes_validate(self):
        replies = ask(
            call(1, **SOLVE),
            call(2, "demo_linalg_solve2", {"A": {"dtype": "f64", "shape": [2, 2], "data": [1, 2, 2, 4]},
                                           "b": {"dtype": "f64", "shape": [2], "data": [1, 1]}}),
            call(3, "demo_vector_scale", {"x": {"dtype": "f64", "shape": [3], "data": [1, 2, 3]},
                                          "factor": 2.5}),
        )
        for mid in (1, 2, 3):
            env = replies[mid]["result"]["structuredContent"]
            self.assertValid(self.env_v, env, f"envelope {mid}")
            self.assertEqual(replies[mid]["result"]["isError"], env["status"] == "error",
                             "C-1: isError tracks the envelope status")
        self.assertEqual(replies[2]["result"]["structuredContent"]["error"]["code"], "E.DOMAIN.SINGULAR")

    def test_claim_follows_the_postconditions(self):
        # Overflow makes all_finite false: the operator still answers, but says it is unverified
        # and names the field the caller must not rely on (E-11, E-13).
        replies = ask(call(1, "demo_vector_scale",
                           {"x": {"dtype": "f64", "shape": [2], "data": [1e308, 1]}, "factor": 10.0}))
        env = replies[1]["result"]["structuredContent"]
        self.assertValid(self.env_v, env, "overflow envelope")
        self.assertEqual(env["status"], "ok")
        self.assertFalse(env["trust"]["checks"]["all_finite"])
        self.assertEqual(env["receipt"]["evidence"]["claim"], "unverified")
        self.assertTrue(any(w["code"] == "W.EVIDENCE.POSTCONDITION_FAILED" for w in env["warnings"]))

    def test_unsupported_request_field_is_rejected(self):
        # MS-8: an implementation without method selection MUST reject exec.method_policy rather
        # than ignore it, because a silently dropped hard constraint is worse than an error.
        args = dict(SOLVE["arguments"], exec={"method_policy": {"require": ["demo:solve2:cramer"]}})
        replies = ask(call(1, SOLVE["name"], args))
        env = replies[1]["result"]["structuredContent"]
        self.assertValid(self.env_v, env, "method_policy envelope")
        self.assertEqual(env["error"]["code"], "E.VALIDATION.SCHEMA")

    def test_same_request_gives_the_same_hashes(self):
        replies = ask(call(1, **SOLVE), call(2, **SOLVE))
        a, b = (replies[i]["result"]["structuredContent"] for i in (1, 2))
        self.assertEqual(a["reproducibility"]["input_hash"], b["reproducibility"]["input_hash"])
        self.assertEqual(a["reproducibility"]["output_hash"], b["reproducibility"]["output_hash"])
        # P-2: exec does not change the question, so the request hash is unchanged by it.
        from aeoi_sdk.envelope import input_hash
        self.assertEqual(input_hash(SOLVE["arguments"]),
                         input_hash(dict(SOLVE["arguments"], exec={"timeout_ms": 1000})))

    def test_canonical_json_matches_rfc8785_examples(self):
        from aeoi_sdk import jcs
        self.assertEqual(jcs.canonical({"b": 1, "a": 2}), '{"a":2,"b":1}')
        self.assertEqual(jcs.canonical([1.0, -0.0, 1e21, 1.5]), "[1,0,1e+21,1.5]")
        self.assertEqual(jcs.canonical("\u00e9"), '"\u00e9"')
        self.assertEqual(jcs.canonical({"\u00e9": 1, "a": 2}), '{"a":2,"\u00e9":1}')


if __name__ == "__main__":
    unittest.main(verbosity=2)
