"""Cross-operator tests for section 4.6."""
from fractions import Fraction
import json
from pathlib import Path
import subprocess
import sys
import unittest
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "sdk/python"))
from aeoi_sdk import accuracy_assessment, Capabilities


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


schema = read(ROOT / "schemas/envelope.schema.json")["$defs"]["AccuracyAssessment"]
validator = Draft202012Validator(schema)
fields = {"linalg.matrix.inv": "/X", "linalg.system.solve": "/x", "linalg.system.lstsq": "/X",
          "linalg.decomp.eig": "/values", "linalg.decomp.svd": "/s", "fit.poly.roots": "/roots",
          "control.lti.poles_zeros": "/poles"}


def check(req, env, field):
    a = env["trust"]["error_estimate"]["accuracy_assessment"]
    validator.validate(a)
    if (a["target_relative_error"] != req["target_relative_error"] or a["field"] != field
            or field[1:] not in env["result"] or ("norm" in a) != (field in ("/X","/x"))):
        raise ValueError("Wrong accuracy target, scope or field")
    return a


class Accuracy(unittest.TestCase):
    def test_requests(self):
        messages = []
        for op in fields:
            folder = ROOT / "examples" / op
            self.assertIn("target_relative_error", read(folder/"input.schema.json")["properties"])
            req = read(folder/"request.accuracy.json")
            for args in [req, {k:v for k,v in req.items() if k!="target_relative_error"},
                         dict(req,target_relative_error=-1)]:
                messages.append(dict(jsonrpc="2.0", id=len(messages),method="tools/call",
                                     params=dict(name=op,arguments=args)))
        raw = subprocess.check_output([ROOT/"rust/target/release/aeoi-mcp"],
              input=b"".join(json.dumps(m).encode()+b"\n" for m in messages),timeout=120)
        env = {r["id"]:r["result"]["structuredContent"] for r in map(json.loads,raw.splitlines())}
        for i in range(0,len(messages),3):
            params = messages[i]["params"]
            check(params["arguments"],env[i],fields[params["name"]])
            self.assertNotIn("accuracy_assessment", env[i+1]["trust"]["error_estimate"])
            self.assertEqual(env[i+2]["error"]["code"],"E.VALIDATION.SCHEMA")
            for key in ("result","warnings","status"):
                self.assertEqual(env[i][key],env[i+1][key])
            self.assertEqual(env[i]["receipt"]["evidence"],env[i+1]["receipt"]["evidence"])

    def test_lstsq_cutoff_and_original_target(self):
        op = "linalg.system.lstsq"
        req = read(ROOT/"examples"/op/"request.cutoff.json")
        aligned = dict(req,B=dict(req["B"],data=[1.,0.]))
        messages = [dict(jsonrpc="2.0",id=i,method="tools/call",params=dict(name=op,arguments=a))
                    for i,a in enumerate((req,aligned))]
        raw = subprocess.check_output([ROOT/"rust/target/release/aeoi-mcp"],
              input=b"".join(json.dumps(m).encode()+b"\n" for m in messages),timeout=120)
        replies = {r["id"]:r["result"] for r in map(json.loads,raw.splitlines())}
        for i,expected in enumerate(("violated","satisfied")):
            env = replies[i]["structuredContent"]
            a = check(messages[i]["params"]["arguments"],env,"/X")
            self.assertEqual(a["reference_problem"],"original_minimum_norm")
            self.assertEqual(a["verdict"],expected)
            self.assertIn("Original untruncated",replies[i]["content"][0]["text"])
            rank = env["trust"]["error_estimate"]["rank_assessment"]
            cutoff = rank["cutoff_review"]
            self.assertEqual((rank["exact_rank"],rank["numerical_rank"]),(2,1))
            self.assertEqual((cutoff["rank_above_tol"],cutoff["at_tol"]),(1,1))
            self.assertEqual(cutoff["verdict"],"consistent")
            self.assertTrue(cutoff["residual_small"] and cutoff["min_norm"])
            self.assertFalse(env["trust"]["checks"]["rank_well_separated"])

    def test_poles_do_not_certify_stability(self):
        op = "control.lti.poles_zeros"
        d = ROOT/"examples"/op
        req = read(d/"request.boundary.json")
        msg = dict(jsonrpc="2.0",id=0,method="tools/call",params=dict(name=op,arguments=req))
        raw = subprocess.check_output([ROOT/"rust/target/release/aeoi-mcp"],input=json.dumps(msg).encode()+b"\n",timeout=60)
        reply = json.loads(raw)["result"]
        a = check(req,reply["structuredContent"],"/poles")
        self.assertEqual(a["verdict"],"satisfied")
        # Exact Routh test for s^3 + a s^2 + b s + c: a*b < c means two right half-plane poles.
        lead,a2,b1,c0 = map(Fraction,req["system"]["den"])
        self.assertEqual(lead,1)
        self.assertLess(a2*b1,c0)
        self.assertIn("does not certify /stable",reply["content"][0]["text"])

    def test_every_implementation_keeps_its_offer(self):
        """AC-1: a tool that lists the target answers it. Any other tool rejects the field (F-3)."""
        for cmd in ([ROOT/"rust/target/release/aeoi-mcp"],
                    [sys.executable, ROOT/"conformance/impls/python_scipy/server.py"]):
            def rpc(messages):
                raw = subprocess.check_output(cmd,input=b"".join(json.dumps(m).encode()+b"\n" for m in messages),timeout=300)
                return {r["id"]:r["result"] for r in map(json.loads,raw.splitlines())}
            offers = {}
            for t in rpc([dict(jsonrpc="2.0",id=0,method="tools/list",params={})])[0]["tools"]:
                op = t["name"].replace("_",".",2)
                if (ROOT/"examples"/op/"request.json").exists():
                    offers[op] = (t["name"], "target_relative_error" in t["inputSchema"].get("properties",{}))
            self.assertGreaterEqual(len(offers),30)
            messages = [dict(jsonrpc="2.0",id=i,method="tools/call",params=dict(name=name,
                             arguments=dict(read(ROOT/"examples"/op/"request.json"),target_relative_error=1e-3)))
                        for i,(op,(name,_)) in enumerate(offers.items())]
            replies = rpc(messages)
            for i,(op,(_,offered)) in enumerate(offers.items()):
                env = replies[i]["structuredContent"]
                with self.subTest(impl=str(cmd[-1]),op=op):
                    if offered:
                        check(messages[i]["params"]["arguments"],env,fields[op])
                    else:
                        self.assertEqual(env["error"]["code"],"E.VALIDATION.SCHEMA")

    def test_scope(self):
        for op,field in fields.items():
            d = ROOT/"examples"/op
            req,env = read(d/"request.accuracy.json"),read(d/"response.accuracy.json")
            check(req,env,field)
            with self.assertRaises(ValueError):
                check(dict(req,target_relative_error=0),env,field)

    def test_actions(self):
        caps = Capabilities(request=["target_relative_error"],envelope=["accuracy_assessment"])
        self.assertEqual(caps.envelope,["accuracy_assessment"])
        self.assertEqual(caps.request,["target_relative_error"])
        for verdict in ("satisfied","violated","inconclusive"):
            a = accuracy_assessment("/x",0,"matrix_1",verdict,"test")
            validator.validate(a)
            self.assertFalse(validator.is_valid(dict(a,recommended_action="accept")))
            self.assertFalse(validator.is_valid(dict(a,metric="per_value_relative_with_multiplicity")))
            del a["reason" if verdict=="inconclusive" else "verification"]
            self.assertFalse(validator.is_valid(a))


if __name__ == "__main__":
    unittest.main()
