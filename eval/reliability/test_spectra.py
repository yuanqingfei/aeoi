"""Offline cross-check of spectral certificates against independent 100-digit results."""
from collections import Counter
import random
import unittest

from spectra import call, independent_error, message

SERVER = "rust/target/release/aeoi-mcp"


class SpectralTests(unittest.TestCase):
    def test_reference(self):
        random_source = random.Random(742)
        trials = []
        for n in range(2, 6):
            for kind in ("symmetric", "general", "tall", "wide"):
                m = n + (kind == "tall")
                cols = n + (kind == "wide")
                a = [[random_source.uniform(-2, 2) for _ in range(cols)] for _ in range(m)]
                if kind == "symmetric":
                    a = [[a[min(i,j)][max(i,j)] for j in range(n)] for i in range(n)]
                op = "svd" if kind in ("tall", "wide") else "eig"
                for t in (1e-8, 1e-18):
                    trials.append((op, a, t))
        replies = call(SERVER, [message(op,i,a,dict(target_relative_error=t))
                               for i,(op,a,t) in enumerate(trials)])
        counts = Counter()
        for i,(op,a,t) in enumerate(trials):
            env = replies[i]["structuredContent"]
            data = env["result"]["s" if op == "svd" else "values"]["data"]
            err = independent_error(op,a,data)
            v = env["trust"]["error_estimate"]["accuracy_assessment"]["verdict"]
            counts[v] += 1
            if v != "inconclusive":
                self.assertEqual(v, "satisfied" if err <= t else "violated", (i,a,t,err))
        self.assertGreaterEqual(counts["satisfied"],12)
        self.assertGreaterEqual(counts["violated"],12)
        print("Reference checks:",dict(counts))

    def test_scope_and_guards(self):
        trials = [
            message("eig",0,[[1,1],[0,1]],{"target_relative_error":0}),
            message("svd",1,[[2,0],[0,0]],{"target_relative_error":0}),
            message("eig",2,[[1]],{"target_relative_error":-1}),
            message("svd",3,[[1]],{"target_relative_error":-1}),
            message("eig",4,[[1,1],[0,1]],{}),
        ]
        env = {k:r["structuredContent"] for k,r in call(SERVER,trials).items()}
        for i in (0,1):
            check = env[i]["trust"]["error_estimate"]["accuracy_assessment"]
            self.assertEqual(check["verdict"],"satisfied")
            self.assertEqual(check["scope"],"values_only")
        for i in (2,3):
            self.assertEqual(env[i]["error"]["code"],"E.VALIDATION.SCHEMA")
        self.assertTrue(env[0]["warnings"])
        self.assertEqual(env[0]["warnings"],env[4]["warnings"])
        self.assertEqual(env[0]["receipt"]["evidence"],env[4]["receipt"]["evidence"])
        self.assertNotIn("accuracy_assessment",env[4]["trust"]["error_estimate"])


if __name__ == "__main__":
    unittest.main()
