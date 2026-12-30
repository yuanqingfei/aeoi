"""P7 input generator. No solver, oracle, model calls or answer-based filtering."""
from fractions import Fraction as F
import hashlib
import json
import random
from blind_cases import OPS, OUTPUT, PANEL, dense, key

DEST = PANEL.with_name("p7-504.jsonl")
GROUPS = ("ordinary", "sensitive", "critical", "35-64", "65-128", "guard")
SIZES = ([35,36,37,38,39,40,41,43,46,49,53,57,61,64],
         [65,66,68,71,74,79,83,89,94,101,108,115,124,128])


def make(op, i):
    g, j = divmod(i, 14)
    r = random.Random(f"p7-9dc78542/{op}/{i}")
    n = SIZES[g-3][j] if g in (3,4) else r.randint(5,13)
    if g == 5:
        n = [16,17,23,24,25,31,35,36,39,40,64,65,128,129][j]
    t = [1e-10, 1e-19, 5e-16, 1e-14, 1e-17, 1e-8, 1e-16][(j+g)%7]
    if g == 2:
        t = [0., 2.**-54, 2.**-53, 1e-16, 1.5e-16, 3e-16, 7e-17][j%7]
    args = dict(target_relative_error=t)
    meta = {}

    def v():
        return r.randint(-2047,2047)/1024

    if op == "roots":
        if g == 1:
            # Three exactly representable factors, including multiple roots.
            a = F(r.randrange(33, 95, 2), 32)
            d = F(0) if j%4 == 0 else F(1, 2**(14+j%8))
            w = (-1 if j%2 else 1)*d*d
            coeff = [1, 0, w-3*a*a, 2*a*(a*a+w)]
            assert all(F(float(c)) == c for c in coeff)
            p = list(map(float, coeff))
            meta = dict(center=float(a), offset=float(d), real=j%2 == 1)
        elif g >= 3:
            # z^n = c, or z^(2h)+b z^h+c = 0, with independent ring radii.
            c = r.randint(1281,65535)/4096
            p = [1]+[0]*(n-1)+[c]
            if n%2 == 0:
                p[n//2] = v()/4
            meta = dict(ring=True)
        else:
            p = [r.choice([-3,7,11])]+[v() for _ in range(n-1)]+[r.randint(2,67)/32]
            if j%4 == 0:
                p += [0,0]
    elif op in ("inv","eig"):
        if g >= 3:
            # Independent 2-5 dimensional blocks permit scalable references.
            a = [[0.]*n for _ in range(n)]
            sizes = []
            start = 0
            while start < n:
                size = min(n-start, r.randint(2,5))
                sizes.append(size)
                for u in range(start,start+size):
                    for w in range(start,u+1):
                        a[u][w] = (8+v() if op=="inv" else v()) if u==w else v()/2
                        if u != w:
                            a[w][u] = a[u][w] if op=="eig" else v()/2
                start += size
            meta = dict(blocks=sizes)
            if g == 5 and j%3 == 1:
                a[0][0] = 2.**(-180-j)
                if op == "inv":
                    a[0][1] = a[1][0] = 1.
        elif op == "eig" and g == 1:
            x = r.randint(513,3000)/1024
            a = [[x, v()+3], [(-1)**j*2.**(-39-3*j), x]]
        else:
            a = [[v() for _ in range(n)] for _ in range(n)]
            if op == "inv":
                for l in range(n):
                    a[l][l] += 20
                if g == 1:
                    a[-1] = [u+2.**(-20-j)*w for u,w in zip(a[0], a[-1])]
            elif j%2:
                a = [[a[min(u,w)][max(u,w)] for w in range(n)] for u in range(n)]
        if op == "eig":
            args["vectors"] = False
    else:
        m,n = n, min(n-1, 3+j%8)
        if g == 0 and j%4 == 1:
            n = m
        if op != "solve" and j%2:
            m,n = n,m
        a = [[v() for _ in range(n)] for _ in range(m)]
        if g == 1 or (g == 5 and j%2 == 0):
            power = (55+j if op=="solve" else 23+2*j)
            if g == 5 and op == "svd":
                power = 150+j
            if m >= n:
                for row in a:
                    row[-1] *= 2.**-power
            else:
                a[-1] = [u*2.**-power for u in a[-1]]
        if op == "svd":
            args["mode"] = "values"
        else:
            b = [[v() for _ in range(1+j%3)] for _ in range(m)]
            args["b" if op=="solve" else "B"] = dense(b if j%3 else [u[0] for u in b])
            if op == "solve":
                args["fallback"] = "exact"
            elif g == 5 and j%2 == 0:
                args["tol"] = 1e-4
    if op == "roots":
        args["p"] = dense(p)
    else:
        args["A"] = dense(a)
    return dict(id=f"p7-{op}-{i+1:02}", op=op, group=GROUPS[g], reference=meta,
                params=dict(name=OPS[op],arguments=args))


if __name__ == "__main__":
    rows = [make(op,i) for op in OPS for i in range(84)]
    old = {key(json.loads(line)) for path in (PANEL, OUTPUT) for line in path.read_bytes().splitlines()}
    inputs = {key(row) for row in rows}
    if len(inputs)!=504 or inputs & old:
        raise ValueError("Duplicate inputs")
    data = b"".join(json.dumps(row,separators=(",",":")).encode()+b"\n" for row in rows)
    with DEST.open("xb") as out:
        out.write(data)
    print(len(data), hashlib.sha256(data).hexdigest())
