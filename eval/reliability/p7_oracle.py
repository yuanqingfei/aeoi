"""Independent P7 adjudication, offline."""
from concurrent.futures import ProcessPoolExecutor
import json
import sys

import mpmath as mp
import holdout as h
from fallback_panel import exact, nearest
from p7_measure import ROOT, check, code, frozen


def reference(row, obj):
    op, meta, args = row["op"], row["reference"], row["params"]["arguments"]
    if not meta:
        return h.oracle(op, args, obj)
    t = mp.mpf(args["target_relative_error"])
    ref = []
    if "blocks" in meta:
        a = h.matrix(args["A"])
        start = 0
        if op == "inv":
            ref = mp.zeros(a.rows)
        for size in meta["blocks"]:
            end = start + size
            block = a[start:end, start:end]
            if any(a[i,j] for i in range(start,end) for j in range(a.cols)
                   if not start <= j < end):
                raise ValueError("Nonzero outside block")
            if op == "inv":
                ref[start:end, start:end] = mp.inverse(block)
            else:
                if block != block.T:
                    raise ValueError("Not symmetric")
                ref.extend(mp.eigsy(block, eigvals_only=True))
            start = end
        if start != a.rows:
            raise ValueError("Missing block")
        if op == "inv":
            return mp.mnorm(h.matrix(obj)-ref,1) <= t*mp.mnorm(ref,1)
    else:
        p = list(map(mp.mpf, args["p"]["data"]))
        if "center" in meta:
            a = mp.mpf(meta["center"])
            d = mp.mpf(meta["offset"]) * (1 if meta["real"] else 1j)
            ref = [-2*a, a+d, a-d]
        else:
            n = len(p)-1
            k = n if n%2 else n//2
            ys = [-p[-1]]
            if n != k:
                b = p[k]
                ys = [(-b+s*mp.sqrt(b*b-4*p[-1]))/2 for s in (-1,1)]
            for y in ys:
                base = mp.root(y,k)
                ref.extend(base*mp.expjpi(mp.mpf(2*i)/k) for i in range(k))
        for z in ref:
            residual = mp.mpf(0)
            for c in p:
                residual = residual*z+c
            if abs(residual) > mp.mpf("1e-90"):
                raise ValueError("Root residual")
    got = [mp.mpc(*z) if isinstance(z,list) else mp.mpf(z) for z in obj["data"]]
    return h.match(got,ref,t)


def evaluate(pair, oracle=reference):
    row, raw = pair
    env = raw.pop("env")
    raw.pop("summary")
    a = check(env)
    op = row["op"]
    verdict = a["verdict"] if a else "error"
    raw.update(op=op, group=row["group"], assessment=a, verdict=verdict,
               error=code(env), met=None, fallback=False)
    if not a:
        if not code(env):
            raise ValueError(row["id"])
        return raw
    args = row["params"]["arguments"]
    if a["field"] != "/"+h.FIELDS[op] or a["target_relative_error"] != args["target_relative_error"]:
        raise ValueError(row["id"])
    obj = env["result"][h.FIELDS[op]]
    if env["result"].get("method") == "exact_normal_equations":
        raw["fallback"] = True
        if nearest(exact(args["A"],args["b"])) != obj["data"]:
            raise ValueError(row["id"])
    for dps in (120,200):
        try:
            with mp.workdps(dps):
                met = bool(oracle(row,obj))
        except Exception as exc:
            if dps == 200:
                raw["unknown"] = type(exc).__name__ + " " + str(exc)[:100]
            continue
        if verdict == "inconclusive" or met == (verdict=="satisfied") or dps==200:
            raw.update(met=met,dps=dps)
            break
    return raw


if __name__ == "__main__":
    panel = frozen()
    with open(sys.argv[1]) as f:
        data = list(map(json.loads,f))
    if len(data)!=504 or {v["case"] for v in data} != panel.keys():
        raise ValueError("Trial set")
    with ProcessPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(evaluate, ((panel[v["case"]],v) for v in data)))
    with ROOT.open("x") as out:
        for r in results:
            if r.get("dps") != 120:
                print(r["case"],r["verdict"],r["met"],r.get("unknown"))
            print(json.dumps(r),file=out)
    print(len(results))
