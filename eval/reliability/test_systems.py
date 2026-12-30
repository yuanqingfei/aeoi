"""Offline MCP regression checks against a 100-digit independent SVD."""
import json
import subprocess
import unittest

import mpmath as mp
from systems import cases


def call(op, a, b, **options):
    def dense(rows):
        return dict(dtype="f64", shape=[len(rows),len(rows[0])], data=sum(rows,[]))
    args = {"A":dense(a), "b" if op == "solve" else "B":dense(b), **options}
    msg = dict(jsonrpc="2.0",id=1,method="tools/call",
               params=dict(name="linalg.system."+op,arguments=args))
    reply = subprocess.check_output(["rust/target/release/aeoi-mcp"],
                                     input=json.dumps(msg).encode()+b"\n",timeout=60)
    return json.loads(reply)["result"]["structuredContent"]


class AccuracyTests(unittest.TestCase):
    def test_svd_reference(self):
        with mp.workdps(100):
            samples = [(op, a, [[v] for v in b], opts) for op, _, a, b, opts, ref in cases()
                       if not isinstance(ref, str)]
            samples += [
                ("solve", [[1,2],[3,1],[2,0]], [[3,1],[2,0],[4,1]], {}),
                ("lstsq", [[0,1,1],[0,2,2],[0,3,3]], [[2,1],[4,3],[6,4]], {}),
            ]
            for op, a, b, opts in samples:
                with self.subTest(op=op, shape=(len(a),len(a[0]),len(b[0]))):
                    base = call(op,a,b)
                    env = call(op,a,b,**{"target_relative_error":1e-8,**opts})
                    for key in ("result","warnings","status"):
                        self.assertEqual(env[key],base[key])
                    self.assertEqual(env["receipt"]["evidence"],base["receipt"]["evidence"])
                    self.assertNotIn("accuracy_assessment",base["trust"]["error_estimate"])
                    u,s,vt = mp.svd_r(mp.matrix(a))
                    pinv = vt.T * mp.diag([1/v if v>mp.mpf("1e-80") else 0 for v in s]) * u.T
                    ref = pinv * mp.matrix(b)
                    field = "x" if op=="solve" else "X"
                    data = env["result"][field]["data"]
                    k = len(b[0])
                    x = mp.matrix([data[j:j+k] for j in range(0,len(data),k)])
                    err = mp.mnorm(x-ref,1)/mp.mnorm(ref,1)
                    verdict = env["trust"]["error_estimate"]["accuracy_assessment"]
                    self.assertEqual(verdict["relative_error_rounded"],float(err))
                    self.assertEqual(verdict["verdict"],
                                     "satisfied" if err<=verdict["target_relative_error"] else "violated")

    def test_negative_target(self):
        for op in ("solve","lstsq"):
            env = call(op, [[1]], [[1]], target_relative_error=-1)
            self.assertEqual(env["error"]["code"],"E.VALIDATION.SCHEMA")


if __name__ == "__main__":
    unittest.main()
