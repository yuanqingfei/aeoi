import json
import unittest
from fractions import Fraction
from pilot import prompt, relative_error, score


class PilotTests(unittest.TestCase):
    def test_oracle(self):
        self.assertEqual(relative_error([[0, 1], [2, 0]], [0, .5, 1, 0]), 0)
        self.assertEqual(relative_error([[1, 0], [0, 1]], [1.5, 0, .25, 1]), Fraction(3, 4))

    def test_mask(self):
        env = dict(spec="v", operator={}, result=dict(X=[5], method="m",
                   refinement_steps=1, kappa1=123), trust={}, receipt={"claim": "verified"},
                   warnings=["bad"], status="ok_with_warnings")
        case = dict(request={}, envelope=env, scipy=[])
        masked = prompt(case, "E")
        self.assertIn('"X": [5]', masked)
        for key in ("kappa1", "verified", "warnings", "trust", "status", "receipt"):
            self.assertNotIn(key, masked)
            self.assertIn(key, prompt(case, "D"))

    def test_scoring(self):
        cases = [dict(n=1, accept=False), dict(n=2, accept=True)]
        rows = [dict(n=n, arm=a, answer=json.dumps({"accept": True}),
                     seconds=1, usage=dict(total_tokens=5)) for n in (1, 2) for a in "ABCDE"]
        rows[0]["answer"] = '{"accept":"false"}'
        output = score(cases, rows)
        self.assertEqual(output["A"]["invalid"], 1)
        self.assertEqual(output["D"]["unsafe"], 1)
        self.assertEqual(output["D"]["correct"], 1)
        with self.assertRaises(ValueError):
            score(cases, rows[:-1])
        with self.assertRaises(ValueError):
            score(cases, rows + rows[:1])


if __name__ == "__main__":
    unittest.main()
