"""Offline checks for RT-9 and unchanged cluster and error handling."""
from collections import Counter
import random
import unittest

from roots import call, message, reference

SERVER = "rust/target/release/aeoi-mcp"


class RootTests(unittest.TestCase):
    def test_reference(self):
        rng = random.Random(743)
        trials = []
        for degree in range(2, 6):
            for factor in (-3, 0.125, 2.0**-100, 2.0**100):
                p = [factor*rng.uniform(0.5,2)] + [
                    factor*rng.uniform(-2,2) for _ in range(degree)]
                for target in (1e-8,1e-18):
                    trials.append((p,target))
        replies = call(SERVER,[message(i,p,t) for i,(p,t) in enumerate(trials)])
        counts = Counter()
        for i,(p,t) in enumerate(trials):
            env = replies[i]["structuredContent"]
            met = reference(p,env["result"]["roots"]["data"],t)
            verdict = env["trust"]["error_estimate"]["accuracy_assessment"]["verdict"]
            counts[verdict] += 1
            if verdict != "inconclusive":
                self.assertEqual(verdict,"satisfied" if met else "violated",(i,p,t))
        print("Root checks:",dict(counts))
        self.assertGreaterEqual(counts["satisfied"],12)
        self.assertGreaterEqual(counts["violated"],12)

    def test_boundaries(self):
        cluster = [1,0,-3,2]
        cases = [([0,0],0), ([3],0), ([1,0],-1), ([1,0],1), (cluster,None),
                 (cluster,1e-8), ([0,0,2,0,0],0), ([3,-1],0)]
        env = {k:r["structuredContent"] for k,r in call(SERVER,[
            message(i,p,t) for i,(p,t) in enumerate(cases)]).items()}
        self.assertEqual(env[0]["error"]["code"],"E.DOMAIN.ZERO_POLYNOMIAL")
        self.assertEqual(env[2]["error"]["code"],"E.VALIDATION.SCHEMA")
        for i,reason in ((1,"no_roots"),(3,"target_outside_certificate")):
            check = env[i]["trust"]["error_estimate"]["accuracy_assessment"]
            self.assertEqual((check["verdict"],check["reason"]),("inconclusive",reason))
        self.assertTrue(env[4]["warnings"])
        self.assertNotIn("accuracy_assessment",env[4]["trust"]["error_estimate"])
        for key in ("result","warnings","status"):
            self.assertEqual(env[4][key],env[5][key])
        self.assertEqual(env[4]["receipt"]["evidence"],env[5]["receipt"]["evidence"])
        self.assertEqual(env[6]["result"]["leading_zeros_removed"],2)
        self.assertEqual(env[6]["result"]["zero_roots"],2)
        for i,verdict in ((6,"satisfied"),(7,"violated")):
            self.assertEqual(env[i]["trust"]["error_estimate"]["accuracy_assessment"]["verdict"],verdict)


if __name__ == "__main__":
    unittest.main()
