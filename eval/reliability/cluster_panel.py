"""Offline P6 validation, single case first, then optional P4 off/on regression."""
import argparse
from collections import Counter
from copy import deepcopy
from fractions import Fraction as F
from itertools import permutations
from pathlib import Path

from fallback_panel import SERVER, ask, assessment, h, panel, regression
from blind_cases import dense

CASE = "blind-roots-28"


def check_default(case, before, after):
    expected = deepcopy(before["trust"])
    if case == CASE:
        if assessment(before).get("reason") != "unresolved_disks":
            raise ValueError("Expected the P5 baseline")
        current = assessment(after)
        if current["verdict"] != "violated" or current["recheck"].get("certificate") != "tight_disks":
            raise ValueError(current)
        expected["error_estimate"]["accuracy_assessment"] = current
    if expected != after["trust"] or any(before[k] != after[k] for k in ("status", "result", "warnings")):
        raise ValueError((case, "unexpected change"))
    if (before["receipt"] or {}).get("evidence") != (after["receipt"] or {}).get("evidence"):
        raise ValueError((case, "receipt evidence changed"))


def first(before, server):
    row = next(r for r in panel() if r["id"] == CASE)
    old, new = [ask(s, [row])[CASE]["structuredContent"] for s in (before, server)]
    check_default(CASE, old, new)
    with h.mp.workdps(120):
        if h.oracle("roots", row["params"]["arguments"], new["result"]["roots"]):
            raise ValueError("Independent oracle disagrees")
    print(CASE, assessment(new), flush=True)


def trials():
    # (x+2a)((x-a)^2 +/- d^2); exact real, repeated and conjugate pairs.
    for a in (1, -2, 4):
        for shift in (0, 14, 20, 24):
            for sign in ((1,) if not shift else (-1, 1)):
                d = F(abs(a), 2**shift) if shift else F(0)
                w = sign*d*d
                p = [F(1), F(0), -3*a*a+w, 2*a*(a*a+w)]
                if any(F(float(x)) != x for x in p):
                    raise ValueError("Rounded coefficients")
                roots = [(-2*a, 0)] + [(a+s*d, 0) if sign < 0 else (a, s*d) for s in (-1, 1)]
                for t in (1e-4, 1e-8, 1e-16, 0.):
                    args = dict(p=dense(list(map(float, p))), target_relative_error=t)
                    yield dict(id=f"cluster-{a}-{shift}-{sign}-{t}", roots=roots,
                               params=dict(name=h.OPS["roots"], arguments=args))


def clusters(before, server):
    rows = list(trials())
    base, new = (ask(s, rows) for s in (before, server))
    counts = Counter()
    for row in rows:
        name = row["id"]
        old, env = [replies[name]["structuredContent"] for replies in (base, new)]
        if any(old[k] != env[k] for k in ("result", "warnings", "status")) or (
                old["receipt"]["evidence"] != env["receipt"]["evidence"]):
            raise ValueError((name, "changed result or guards"))
        got = [(F(x), F(y)) for x,y in env["result"]["roots"]["data"]]
        t = F(row["params"]["arguments"]["target_relative_error"])
        met = any(all((x-u)**2+(y-v)**2 <= t*t*(u*u+v*v)
                      for (x,y),(u,v) in zip(got, perm, strict=True))
                  for perm in permutations(row["roots"]))
        was, now = (assessment(e)["verdict"] for e in (old, env))
        if (was != "inconclusive" and was != now) or (now != "inconclusive" and (now == "satisfied") != met):
            raise ValueError((name, was, now, met))
        counts[was, now] += 1
    if sum(counts.values()) != 84 or any(now == "inconclusive" for _, now in counts):
        raise ValueError(("Cluster regression", counts))
    print("Exact permutation checks", counts, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--before", required=True, help="P5 release MCP")
    parser.add_argument("--server", default=SERVER)
    parser.add_argument("--output", type=Path, help="Also run 300 cases with fallback off and on")
    args = parser.parse_args()
    first(args.before, args.server)
    if args.output:
        regression(args.server, args.before, args.output, check_default)
    clusters(args.before, args.server)
