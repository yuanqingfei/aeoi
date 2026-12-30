"""Generate inputs only. No MCP calls, model responses or references."""
import hashlib
import json
import random
from holdout_cases import OPS, PANEL, dense

OUTPUT = PANEL.with_name("blind-300.jsonl")
GROUPS = ["ordinary", "stress", "extended", "extended_stress", "outside"]


def case(op, i):
    g, j = divmod(i, 10)
    rng = random.Random(f"blind-20261230-v1/{op}/{i}")
    n = [4+j%6, 5+j%5, 17+j%8, 24-j%8, 25+j][g]
    t = [1e-8, 1e-18, 1e-14, 1e-16, 1e-12, 1e-20, 5e-16, 1e-10, 5e-17, 1e-6][(j+3*g)%10]
    args = dict(target_relative_error=t)
    stress = g in (1, 3)

    def v():
        return rng.randint(-997, 997)/512

    if op == "roots":
        if g == 1:
            x = rng.randint(65, 511)/128
            # Close real or conjugate roots, sometimes with a third neighbour.
            eps = (-1)**j * 2.**(-38-j)
            p = [1, -2*x, x*x-eps] if j < 5 else [1, -3*x, 3*x*x, -x**3+eps]
        elif g == 3:
            # A tight pair near x and a ring of well-separated roots.
            x = rng.randint(35, 90)/128
            q = [1, -2*x, x*x-2.**(-32-j)]
            p = q+[0]*(n-5)+[-2*u for u in q]
        else:
            p = [1]+[v()/(1 if g == 0 else 16) for _ in range(n-1)]+[rng.randint(15, 255)/64]
            if g == 0 and j%3 == 0:
                p += [0, 0]
        args["p"] = dense(p)
    else:
        m = n
        if op in ("solve", "lstsq", "svd"):
            n = 3+j%6 if m >= 17 else m-1
            if j%3 == 0 and op != "solve":
                m, n = n, m
        if op == "inv":
            a = [[v() if abs(k-l) <= 2 else 0 for l in range(n)] for k in range(n)]
            for k in range(n):
                a[k][k] += 9
        elif op == "eig":
            if g == 1:
                x = rng.randint(9, 1001)/256
                a = [[x, rng.randint(1, 61)/8], [(-1)**j*2.**(-52-4*j), x]]
            elif g == 0 and j%2:
                a = [[v() for _ in range(n)] for _ in range(n)]
            else:
                a = [[0.]*n for _ in range(n)]
                for k in range(n):
                    a[k][k] = 2+v()*2**-38 if stress else v()
                    if k:
                        a[k-1][k] = a[k][k-1] = v()*(2**-39 if stress else 1)
            args["vectors"] = False
        else:
            a = [[v() for _ in range(n)] for _ in range(m)]
        if stress and op != "eig":
            if m < n or op == "inv":
                a = list(map(list, zip(*a)))
            for row in a:
                row[-1] = row[0]+row[-1]*2.**(-23-3*j)
            if m < n or op == "inv":
                a = list(map(list, zip(*a)))
        if op in ("solve", "lstsq"):
            b = [[v() for _ in range(1+j%3)] for _ in range(m)]
            args["b" if op == "solve" else "B"] = dense(b if j%3 else [u[0] for u in b])
        if op == "svd":
            args["mode"] = "values"
        args["A"] = dense(a)
    return dict(id=f"blind-{op}-{i+1:02}", group=GROUPS[g], op=op,
                params=dict(name=OPS[op], arguments=args))


def key(row):
    args = row["params"]["arguments"]
    obj = args.get("A", args.get("p"))
    return tuple(obj["shape"]), tuple(obj["data"])


if __name__ == "__main__":
    rows = [case(op, i) for op in OPS for i in range(50)]
    previous = {key(json.loads(line)) for line in PANEL.read_bytes().splitlines()}
    keys = {key(r) for r in rows}
    if len(keys) != 300 or keys & previous:
        raise ValueError("Duplicate inputs")
    raw = b"".join(json.dumps(r, separators=(",", ":")).encode()+b"\n" for r in rows)
    with OUTPUT.open("xb") as f:
        f.write(raw)
    print(hashlib.sha256(raw).hexdigest())
