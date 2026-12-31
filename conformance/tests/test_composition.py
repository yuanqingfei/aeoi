"""Independent MCP checks for the optional composition profile (section 4.4)."""
from pathlib import Path
import json
import sys
import unittest

from jsonschema import Draft202012Validator
import numpy as np
from scipy.linalg import expm, solve_continuous_are

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "conformance"))
from aeoi_conformance import McpClient
import aeoi_hash as H


def digest(obj):
    return H.sha256_hex(H.jcs(obj).encode("utf-8"))


def example(name):
    return json.loads((ROOT / "examples" / name).read_text(encoding="utf-8"))


class Composition(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cli = McpClient("rust/target/release/aeoi-mcp")
        cls.cli.request("initialize", {"protocolVersion":"2025-06-18", "capabilities":{},
                                        "clientInfo":{"name":"composition","version":"1"}})
        cls.cli.notify("notifications/initialized")
        for name in ("composition", "composition-result"):
            msg = cls.cli.request("resources/read", {"uri":f"aeoi://schemas/{name}/1"})
            schema = json.loads(msg["result"]["contents"][0]["text"])
            Draft202012Validator.check_schema(schema)
            if name == "composition-result":
                cls.validator = Draft202012Validator(schema)

    @classmethod
    def tearDownClass(cls):
        cls.cli.close()

    def call(self, plan, error=None):
        res = self.cli.request("tools/call", {"name":"aeoi_compose","arguments":plan})["result"]
        self.assertEqual(res["isError"], bool(error))
        v = res["structuredContent"]
        self.validator.validate(v)
        if error:
            self.assertEqual(v["error"]["code"], error)
            return v
        self.assertEqual(v["status"], "ok")
        for i, node in enumerate(v["steps"]):
            env = node["envelope"]
            op = node["operator"]
            schema = example(op + "/input.schema.json")
            req = H.request_fingerprint(op, env["operator"]["version"], H.input_hash(node["arguments"], schema))
            result = H.result_fingerprint(req, H.output_hash(env["result"]))
            receipt = env["receipt"]
            self.assertEqual(receipt["fingerprint"]["result"], result)
            for edge in node["dependencies"]:
                self.assertLess(edge["source"], i)
                parent = v["steps"][edge["source"]]
                self.assertEqual(edge["source_chain"], parent["chain"])
                for key in ("request", "result"):
                    self.assertEqual(edge["fingerprint"][key], parent["envelope"]["receipt"]["fingerprint"][key])
            self.assertEqual(node["chain"], digest(dict(format="aeoi-node/1",request=req,result=result,
                evidence=receipt["evidence"],dependencies=node["dependencies"],effective_claim=node["effective_claim"])))
        self.assertEqual(v["chain"], digest(dict(format="aeoi-composition/1",steps=[n["chain"] for n in v["steps"]])))
        return v

    def test_lqr_closed_loop(self):
        q = example("control.design.lqr/compose.step.json")
        v = self.call(q)
        design, response = v["steps"]
        A, B = np.array([[0.,1.],[0.,0.]]), np.array([[0.],[1.]])
        K = B.T @ solve_continuous_are(A, B, np.eye(2), np.eye(1))
        np.testing.assert_allclose(design["envelope"]["result"]["K"]["data"], K[0], atol=1e-12, rtol=0)
        acl = response["arguments"]["system"]["A"]
        self.assertEqual(response["dependencies"][0]["value_hash"],digest(acl))
        np.testing.assert_allclose(acl["data"], (A-B@K).ravel(), atol=1e-12, rtol=0)
        aug = np.zeros((3,3))
        aug[:2,:2], aug[:2,2:] = A-B@K, B
        reference = [expm(t*aug)[0,2] for t in np.arange(17)/4]
        np.testing.assert_allclose(response["envelope"]["result"]["y"]["value"]["data"],
                                   reference, atol=1e-11, rtol=0)
        q["expected_chain"] = v["chain"]
        self.call(q)
        q["steps"][1]["arguments"]["time"]["dt"] = 0.5
        self.call(q, "chain_mismatch")

    def test_dose_units_and_profile_limits(self):
        plan = example("stats.doseresponse.bmd/compose.units.json")
        src, dst = self.call(plan)["steps"]
        r = src["envelope"]["result"]
        self.assertAlmostEqual(r["bmd"], 2/7, places=9)
        self.assertAlmostEqual(dst["arguments"]["dose"][1], 2000/7, places=8)
        transfer = dst["dependencies"][0]["unit_transfer"]
        self.assertEqual(transfer["factor"], 1000)
        interval = transfer["input_statistical"]
        self.assertEqual(interval["unit"], "ug/kg")
        self.assertEqual(interval["scope"], "/dose/1")
        self.assertEqual(interval["lower"], r["bmdl"]*1000)
        self.assertEqual(interval["upper"], r["bmdu"]*1000)
        self.assertEqual(interval["confidence_level"], r["confidence_level"])
        self.assertEqual(interval["sidedness"], "one_sided_each")
        for code, err in [("mg/kg/d","unit_mismatch"),("1","unit_mismatch"),("unknown","unit_unknown")]:
            plan["steps"][1]["arguments"]["units"]["dose"] = code
            self.call(plan, err)

    def test_state_basis(self):
        plan = example("control.design.lqr/compose.units.json")
        v = self.call(plan)
        step = v["steps"][1]
        transfer = step["dependencies"][0]["unit_transfer"]
        self.assertEqual(transfer["factors"], [100, 1])
        np.testing.assert_allclose(step["arguments"]["system"]["A"]["data"],
                                   [0, 100, -0.01, -np.sqrt(3)], atol=1e-12, rtol=0)
        y = step["envelope"]["result"]["y"]
        self.assertEqual(y["unit"], "m")
        golden = self.call(example("control.design.lqr/compose.step.json"))
        reference = golden["steps"][1]["envelope"]["result"]["y"]["value"]["data"]
        np.testing.assert_allclose(y["value"]["data"], reference, atol=1e-11, rtol=0)
        plan["steps"][1]["arguments"]["units"]["state"][1] = "kg"
        self.call(plan, "unit_mismatch")

    def test_block_and_recheck(self):
        q = example("pde.parabolic.pdepe/compose.blocked.json")
        self.assertEqual(len(self.call(q, "unreliable_source")["steps"]), 1)
        q = example("pde.parabolic.pdepe/compose.boundary.json")
        v = self.call(q)
        self.assertEqual(v["steps"][0]["effective_claim"], "unverified")
        edge = v["steps"][1]["dependencies"][0]
        self.assertEqual(edge["recheck"]["coverage"], "full")
        self.assertEqual(edge["recheck"]["scope"], "/u/data/11")
        q["steps"][1]["bindings"][0]["from"] = "/u/data/12"
        self.call(q, "recheck_failed")

    def test_accuracy_target_and_notices(self):
        # CP-8, CP-9: the inverse of the 12 x 12 Hilbert matrix is off by about 7e-6.
        n = 12
        A = dict(dtype="f64", shape=[n, n], data=[1/(i+j+1) for i in range(n) for j in range(n)])
        def plan(**target):
            return dict(steps=[dict(operator="linalg.matrix.inv", arguments=dict(A=A, **target)),
                               dict(operator="linalg.matrix.norm", arguments=dict(x=None),
                                    bindings=[{"source":0,"from":"/X","to":"/x"}])])
        blocked = self.call(plan(target_relative_error=1e-8), "accuracy_violated")
        self.assertEqual(len(blocked["steps"]), 1)
        self.assertEqual(blocked["notices"], [dict(step=0, operator="linalg.matrix.inv",
                         warnings=["W.NUMERICAL.ILL_CONDITIONED"], accuracy="violated")])
        # No target: same execution and claim as before, but the source warning is visible at the top.
        v = self.call(plan())
        self.assertEqual(v["effective_claim"], "verified")
        self.assertEqual(v["notices"], [dict(step=0, operator="linalg.matrix.inv",
                                             warnings=["W.NUMERICAL.ILL_CONDITIONED"])])
        # Notices are derived: every step with a warning is listed, and no other.
        for name in ("control.design.lqr/compose.step.json", "pde.parabolic.pdepe/compose.boundary.json"):
            v = self.call(example(name))
            want = [i for i, s in enumerate(v["steps"]) if s["envelope"]["warnings"]]
            self.assertEqual([x["step"] for x in v.get("notices", [])], want)


if __name__ == "__main__":
    unittest.main()
