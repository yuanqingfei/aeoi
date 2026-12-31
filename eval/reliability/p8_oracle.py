"""P8 independent checks. No network."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import json
import sys
import mpmath as mp
import holdout as h
from p7_oracle import evaluate
from p8_measure import LOCAL, panel


def reference(row,obj):
    meta,op,args = row["reference"],row["op"],row["params"]["arguments"]
    if not meta:
        return h.oracle(op,args,obj)
    t = mp.mpf(args["target_relative_error"])
    ref = []
    if op=="roots":
        p = list(map(mp.mpf,args["p"]["data"]))
        if "factors" in meta:
            ref = list(map(mp.mpf,meta["factors"]))
            k,ys = 1,ref
        else:
            k,ys = meta["k"],list(map(mp.mpf,meta["rings"]))
            for y in ys:
                z = mp.root(y,k)
                ref.extend(z*mp.expjpi(mp.mpf(2*i)/k) for i in range(k))
        coeffs = [mp.mpf(1)]
        for y in ys:
            coeffs = [a-y*b for a,b in zip(coeffs+[0],[0]+coeffs)]
        if coeffs!=p[::k] or any(v for i,v in enumerate(p) if i%k):
            raise ValueError("Factorization")
        for z in ref:
            v = 0
            for c in coeffs:
                v = v*z**k+c
            if abs(v)>mp.mpf("1e-90"):
                raise ValueError("Root residual")
    else:
        a = h.matrix(args["A"])
        n = a.rows
        if "parts" in meta:
            parts = meta["parts"]
            if sorted(sum(parts,[]))!=list(range(n)):
                raise ValueError("Invalid partition")
            groups = {i:k for k,b in enumerate(parts) for i in b}
            if any(a[i,j] for i in range(n) for j in range(n) if groups[i]!=groups[j]):
                raise ValueError("Off-block input")
            if op=="inv":
                ref = mp.zeros(n)
            for b in parts:
                block = mp.matrix([[a[i,j] for j in b] for i in b])
                if op=="inv":
                    inverse = mp.inverse(block)
                    for i,u in enumerate(b):
                        for j,v in enumerate(b):
                            ref[u,v] = inverse[i,j]
                else:
                    if block!=block.T:
                        raise ValueError("Asymmetric block")
                    ref.extend(mp.eigsy(block,eigvals_only=True))
        elif "triangular" in meta:
            if any(a[i,j] for i in range(n) for j in range(i)):
                raise ValueError("Not triangular")
            ref = [a[i,i] for i in range(n)]
        elif "chain" in meta:
            d,b = a[0,0],a[0,1]
            if any(a[i,j]!=(d if i==j else b if abs(i-j)==1 else 0)
                   for i in range(n) for j in range(n)):
                raise ValueError("Invalid chain")
            if op=="inv":
                ref = mp.inverse(a)
            else:
                ref = [d+2*b*mp.cospi(mp.mpf(j)/(n+1)) for j in range(1,n+1)]
                for z in ref:
                    u,v = 0,1
                    for _ in range(n):
                        u,v = v,((z-d)/b)*v-u
                    if abs(v)>mp.mpf("1e-90"):
                        raise ValueError("Chain residual")
        else:
            raise ValueError("Unknown reference")
        if op=="inv":
            return mp.mnorm(h.matrix(obj)-ref,1)<=t*mp.mnorm(ref,1)
    got = [mp.mpc(*v) if isinstance(v,list) else mp.mpf(v) for v in obj["data"]]
    return h.match(got,ref,t)


def repeat(row,env,dps=200):
    """Higher-precision sensitivity check on the original reference."""
    with mp.workdps(dps):
        return bool(reference(row,env["result"][h.FIELDS[row["op"]]]))


def adjudicate(pair):
    row,raw = pair
    env = raw["env"]
    out = evaluate(pair,reference)
    if row["op"]=="lstsq" and out["met"] is not None:
        args,res = row["params"]["arguments"],env["result"]
        evidence = env["trust"]["error_estimate"].get("rank_assessment",{})
        detail = evidence.get("cutoff_review",{})
        out.update(retained=res["rank"],tol_source=res["tol_source"],cutoff=detail)
        for dps in (120,200):
            with mp.workdps(dps):
                u,s,v = mp.svd_r(h.matrix(args["A"]))
                tol = mp.mpf(res["tol"])
                above,equal = sum(z>tol for z in s),sum(z==tol for z in s)
                ref = v.T*mp.diag([1/z if z>tol else 0 for z in s])*u.T*h.matrix(args["B"])
                num = mp.mnorm(h.matrix(res["X"])-ref,1)
                den = mp.mnorm(ref,1)
                out.update(above=above,equal=equal,cutoff_met=bool(num<=args["target_relative_error"]*den))
                if detail.get("verification")!="exact_gram_count":
                    break
                out["cutoff_conflict"] = ((above,equal)!=(detail["rank_above_tol"],detail["at_tol"])
                      or (above==res["rank"])!=(detail["verdict"]=="consistent"))
                if not out["cutoff_conflict"]:
                    break
    return out


if __name__=="__main__":
    inputs = panel()
    with open(sys.argv[1]) as f:
        records = list(map(json.loads,f))
    if len(records)!=1008 or inputs.keys()!={r["case"] for r in records}:
        raise ValueError("Missing cases")
    if sys.argv[2:]==["--verify200"]:
        truth = {r["case"]:r["met"] for r in map(json.loads,LOCAL.read_bytes().splitlines())}
        with ProcessPoolExecutor(max_workers=3) as pool:
            checks = pool.map(repeat,(inputs[r["case"]] for r in records),
                              (r["env"] for r in records))
            changed = [v["case"] for v,b in zip(records,checks,strict=True)
                       if b!=truth[v["case"]]]
        print("200-digit differences",changed)
        sys.exit(bool(changed))
    with ProcessPoolExecutor(max_workers=4) as pool:
        results = []
        for r in pool.map(adjudicate,((inputs[v["case"]],v) for v in records)):
            if r.get("dps")!=120 or r.get("cutoff_conflict"):
                print(r["case"],r["verdict"],r["met"],r.get("unknown"),flush=True)
            results.append(r)
            if len(results)%120==0:
                print(len(results),flush=True)
    with LOCAL.open("x") as f:
        for r in results:
            print(json.dumps(r,allow_nan=False),file=f)
    print(Counter((r["verdict"],r["met"]) for r in results))
