"""Search outside the frozen P9 panel: can /poles meet its target while /stable is wrong? Offline."""
from collections import Counter
import random
import subprocess

import mpmath as mp

from blind_local import SERVER, message
import holdout as h
from p7_measure import call, check
from p9_poles import polynomial_roots

if __name__ == "__main__":
    rng = random.Random(9001)
    counts, shown = Counter(), 0
    with subprocess.Popen([SERVER], stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
        for t in range(3000):
            w, c = rng.uniform(.5, 40), rng.uniform(.2, 5)
            e = rng.choice((-1, 1))*2.**-rng.randint(44, 56)
            # (s^2 + 2ew s + w^2)(s + c), rounded once per coefficient.
            den = [1., 2*e*w+c, w*w+2*e*w*c, w*w*c]
            row = dict(id="x", params=dict(name="control.lti.poles_zeros", arguments=dict(
                system=dict(kind="tf", num=[1.], den=den, ts=0.), dcgain=False, target_relative_error=1e-15)))
            _, (env, _) = call(proc, message(row))
            with mp.workdps(120):
                ref = polynomial_roots(den)
                met = h.match([mp.mpc(*z) for z in env["result"]["poles"]["data"]], ref, mp.mpf(1e-15))
                stable = max(mp.re(z) for z in ref) < 0
            verdict = check(env)["verdict"]
            if verdict == "inconclusive" or (verdict == "satisfied") != met:
                raise ValueError((den, verdict, met))
            same = stable == env["result"]["stable"]
            counts[verdict, "stable correct" if same else "stable WRONG"] += 1
            if not same and verdict == "satisfied" and shown < 3:
                shown += 1
                print(den, "exact max Re", mp.nstr(max(mp.re(z) for z in ref), 5), "returned", env["result"]["poles"]["data"], env["result"]["stable"])
        proc.stdin.close()
    print(dict(counts))
