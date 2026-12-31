"""P9: frozen pole panel against 120- and 200-digit references. Offline."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import copy
import json
from math import ceil
from pathlib import Path
from statistics import median
import subprocess

from jsonschema import Draft202012Validator
import mpmath as mp

from blind_local import SERVER, message
import holdout as h
from p7_measure import call, check, frozen
from p9_cases import DEST

DIGEST = "3642aa43b7d86feb5ddbe8dbd9325eb4aa46bbf0ca45f8e6ddefbad335126434"


def polynomial_roots(p, factors=None):
    p = list(map(mp.mpf, p))
    while p[0] == 0:
        p.pop(0)
    zeros = 0
    while p[-1] == 0:
        p.pop()
        zeros += 1
    if factors is None:
        ref = mp.polyroots(p, maxsteps=1000, extraprec=4*mp.mp.prec) if len(p) > 1 else []
    else:
        q = [mp.mpf(1)]
        for z in factors:
            q = [a-z*b for a, b in zip(q+[0], [0]+q)]
        if [p[0]*c for c in q] != p:
            raise ValueError("Factorization")
        ref = factors
    for z in ref:
        size = sum(abs(c)*abs(z)**(len(p)-1-i) for i, c in enumerate(p))
        if abs(mp.polyval(p, z)) > mp.mpf(10)**(-mp.mp.dps+25)*size:
            raise ValueError("Root residual")
    return list(ref)+[mp.mpf(0)]*zeros


def reference(row):
    """Exact stored poles at the current precision. Structure is checked against the stored entries."""
    system, meta = row["params"]["arguments"]["system"], row["reference"]
    if system["kind"] == "tf":
        p = system["den"]
        if "factors" in meta:
            return polynomial_roots(p, list(map(mp.mpf, meta["factors"])))
        if "rings" in meta:
            k, ys = meta["k"], list(map(mp.mpf, meta["rings"]))
            if any(c for i, c in enumerate(p) if i % k):
                raise ValueError("Not a comb")
            polynomial_roots(p[::k], ys)
            return [mp.root(y, k, j) for y in ys for j in range(k)]
        return polynomial_roots(p)
    a = h.matrix(system["A"])
    n = a.rows
    if "chain" in meta:
        d, b = a[0, 0], a[0, 1]
        if any(a[i, j] != (d if i == j else b if abs(i-j) == 1 else 0) for i in range(n) for j in range(n)):
            raise ValueError("Not a chain")
        return [d+2*b*mp.cospi(mp.mpf(j)/(n+1)) for j in range(1, n+1)]
    if "blocks" in meta:
        owner = {i: k for k, pair in enumerate(meta["blocks"]) for i in pair}
        if len(owner) != n or any(a[i, j] for i in range(n) for j in range(n) if owner[i] != owner[j]):
            raise ValueError("Not decoupled")
        ref = []
        for i, j in meta["blocks"]:
            ref += polynomial_roots([1, -a[i, i]-a[j, j], a[i, i]*a[j, j]-a[i, j]*a[j, i]])
        return ref
    if "triangular" in meta:
        if any(a[i, j] for i in range(n) for j in range(i)):
            raise ValueError("Not triangular")
        return [a[i, i] for i in range(n)]
    if "companion" in meta:
        p = meta["companion"]
        if p[0] != 1 or any(a[i, j] != (-mp.mpf(p[j+1]) if i == 0 else mp.mpf(i == j+1)) for i in range(n) for j in range(n)):
            raise ValueError("Not a companion matrix")
        return polynomial_roots(p)
    return list(mp.eig(a, left=False, right=False))


def judge(pair):
    row, raw = pair
    args, env = row["params"]["arguments"], raw["env"]
    out = dict(case=row["id"], group=row["group"], ns=raw["ns"], assessment=check(env), met=None)
    if set(row["reference"]) & {"unsupported", "no_poles"}:
        return out
    got = [mp.mpc(*z) for z in env["result"]["poles"]["data"]]
    seen = []
    for dps in (120, 200):
        with mp.workdps(dps):
            ref = reference(row)
            met = bool(h.match(got, ref, mp.mpf(args["target_relative_error"])))
            # Distance to the boundary; anything below reference accuracy is on it, hence not stable.
            edge = max(abs(z)-1 for z in ref) if args["system"]["ts"] else max(mp.re(z) for z in ref)
            seen.append((met, bool(edge < -mp.mpf(10)**(-dps//2))))
            out["margin"] = float(-edge)
    if seen[0] != seen[1]:
        raise ValueError((row["id"], "120/200 digits disagree"))
    out.update(met=met, degree=len(got), stable_reported=env["result"]["stable"], stable_exact=seen[0][1])
    return out


def measure(rows, before):
    schema = json.loads(Path("schemas/envelope.schema.json").read_bytes())
    validator = Draft202012Validator(schema["$defs"]["AccuracyAssessment"])
    data = []
    pipes = dict(stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    with subprocess.Popen([SERVER], **pipes) as new, subprocess.Popen([before], **pipes) as old:
        for i, row in enumerate(rows.values()):
            off = copy.deepcopy(row)
            del off["params"]["arguments"]["target_relative_error"]
            msgs, ns = (message(off), message(row)), [[], []]
            for rep in range(3):
                for k in ((0, 1), (1, 0))[(i+rep) % 2]:
                    t, reply = call(new, msgs[k])
                    ns[k].append(t)
                    if k:
                        env, text = reply
                    else:
                        plain = reply[0]
            _, (base, _) = call(old, msgs[0])
            keys = ("status", "result", "warnings", "trust", "error")
            a = check(env)
            if env["status"] == "error":
                raise ValueError((row["id"], env["error"]))
            stripped = copy.deepcopy(env)
            del stripped["trust"]["error_estimate"]["accuracy_assessment"]
            for other in (plain, stripped):
                if any(base[k] != other[k] for k in keys):
                    raise ValueError((row["id"], "Changed outside the assessment"))
            validator.validate(a)
            if a["field"] != "/poles" or not text.startswith("Accuracy of /poles: "+a["verdict"]):
                raise ValueError((row["id"], "Field or summary"))
            data.append((row, dict(env=env, ns=ns)))
        new.stdin.close()
        old.stdin.close()
    return data


def report(rows, results):
    groups = {}
    for r in results:
        a, meta = r["assessment"], rows[r["case"]]["reference"]
        expected = "unsupported_representation" if "unsupported" in meta else "no_poles" if "no_poles" in meta else None
        if expected and a.get("reason") != expected:
            raise ValueError((r["case"], a))
        verdict = a["verdict"]
        kind = verdict if verdict != "inconclusive" else "inconclusive:"+a["reason"]
        groups.setdefault(r["group"], Counter())[kind] += 1
        if verdict != "inconclusive" and (verdict == "satisfied") != r["met"]:
            groups[r["group"]]["FALSE "+verdict] += 1
            print("CONFLICT", r["case"], verdict)
    for g, c in groups.items():
        print(g, dict(c))
    print("total", dict(sum(groups.values(), Counter())))
    print("certificates", Counter(r["assessment"].get("recheck", {}).get("certificate") for r in results if r["met"] is not None))
    wrong = [r for r in results if r["met"] is not None and r["stable_reported"] != r["stable_exact"]]
    print("stable flag wrong", len(wrong))
    for r in wrong:
        print(" ", r["case"], "reported", r["stable_reported"], "margin %.3g" % r["margin"], r["assessment"]["verdict"])
    delta = sorted((median(r["ns"][1])-median(r["ns"][0]))/1e6 for r in results)
    print("added ms median %.3f p95 %.3f max %.3f" % (median(delta), delta[ceil(.95*len(delta))-1], delta[-1]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--before", required=True, help="release aeoi-mcp built from 5e9e9ab")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    rows = frozen(DEST, DIGEST)
    with ProcessPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(judge, measure(rows, args.before)))
    if args.out:
        with args.out.open("x") as f:
            for r in results:
                print(json.dumps(r, allow_nan=False), file=f)
    report(rows, results)
