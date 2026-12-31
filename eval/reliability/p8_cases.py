"""P8 input-only generator. Never query the solver, a reference or a model."""
import hashlib
import json
import random
from fractions import Fraction as F

from blind_cases import OPS, OUTPUT, PANEL, dense, key
from p7_cases import DEST as P7

DEST = P7.with_name("p8-1008.jsonl")
GROUPS = ("dense","engineering","sensitive","threshold","medium","large","guard")


def make(op,i):
    g,j = divmod(i,24)
    r = random.Random(f"p8-466d59e/{op}/{i}")
    n = (r.randint(5,13) if g<4 else r.randint(18,39) if g==4 else
         r.randint(42,104) if g==5 else [16,17,24,25,35,64,65,89,93,120,128,129][j%12])
    t = [1e-17,1e-9,2e-16,1e-19,1e-13,1e-16,1e-11,4e-16][(i+g)%8]
    if g==3:
        t = [0.,2.**-54,2.**-53,1.1e-16,1.9e-16,2.5e-16][j%6]
    args = dict(target_relative_error=t)
    meta = {}

    def v():
        return r.randint(-8189,8189)/4096

    def chain(size):
        # Uniform nearest-neighbour coupling with a grounding term.
        b = -r.randint(513,6013)/4096
        a = -2*b+r.randint(33,10013)/4096
        return [[a if x==y else b if abs(x-y)==1 else 0 for y in range(size)] for x in range(size)]

    if op=="roots":
        if g==2:
            # Exactly representable split/repeated pair and two remote real roots.
            center = F(r.randrange(257,1019,2),512)
            delta = F(0) if j%4==0 else F(1,2**(12+j%7))
            factors = [center-delta,center+delta,F(-r.randint(5,17),4),F(-1,4)]
            p = [F(1)]
            for root in factors:
                p = [a-root*b for a,b in zip(p+[0],[0]+p)]
            assert all(F(float(c))==c for c in p)
            p = list(map(float,p))
            meta = dict(factors=list(map(float,factors)))
        elif g>=5 or (g==4 and j%2):
            # P(z) = Q(z^k), with 1 to 4 rings. Degree divides the requested size.
            s = (1+j%4) if g!=6 else (2 if n%2==0 else 1)
            k = n//s
            ys = [r.randint(3,29)/32,-r.randint(35,59)/32,
                  r.randint(66,95)/32,-r.randint(102,127)/32][:s]
            q = [1.]
            for y in ys:
                q = [a-y*b for a,b in zip(q+[0],[0]+q)]
            p = [0.]*(k*s+1)
            p[::k] = q
            meta = dict(rings=ys,k=k)
        elif g==1:
            # Cascade of damped quadratic sections.
            p = [1.]
            for l in range(2+j%4):
                c = [1.,-r.randint(1,15)/16,r.randint(12,30)/32]
                acc = [0.]*(len(p)+2)
                for h,x in enumerate(p):
                    for z,y in enumerate(c):
                        acc[h+z] += x*y
                p = acc
        else:
            p = [r.choice([3,5,-7])]+[v() for _ in range(n-1)]+[r.randint(1,87)/64]
            if j%5==0:
                p.extend([0.,0.])
        args["p"] = dense(p)
    elif op in ("eig","inv"):
        if g==1 or (g==4 and j%2==0) or (g>=5 and j%3==0 and (op=="eig" or n<=64)):
            a = chain(n)
            meta = dict(chain=True)
        elif g>=5:
            order = r.sample(range(n),n)
            a = [[0.]*n for _ in range(n)]
            blocks = []
            while order:
                b = r.randint(2,9)
                ids,order = order[:b],order[b:]
                blocks.append(ids)
                for h,x in enumerate(ids):
                    a[x][x] = v()+(13 if op=="inv" else 0)
                    for y in ids[:h]:
                        a[x][y] = v()/2
                        a[y][x] = a[x][y] if op=="eig" else v()/2
            meta = dict(parts=blocks)
        else:
            a = [[v() for _ in range(n)] for _ in range(n)]
            if op=="inv":
                for l in range(n):
                    a[l][l] += 2*n+1
                if g==2:
                    a[-1] = [x+2.**(-17-j)*y for x,y in zip(a[1],a[-1])]
            elif g==2:
                # Nonnormal triangular matrix with close diagonal values.
                x = r.randint(33,4999)/1024
                for l in range(n):
                    a[l][:l] = [0.]*l
                    a[l][l] = x+l*2.**(-16-j)
                meta = dict(triangular=True)
            elif g==4 or j%2:
                a = [[a[min(x,y)][max(x,y)] for y in range(n)] for x in range(n)]
        args["A"] = dense(a)
        if op=="eig":
            args["vectors"] = False
    else:
        m,n = n,min(n-1,3+j%10)
        if g==0 and j%3==0:
            n = m
        if op!="solve" and j%2:
            m,n = n,m
        a = [[v() for _ in range(n)] for _ in range(m)]
        if g==1:
            # Calibration design matrix with an intercept and polynomial features.
            n = min(n,6)
            xs = r.sample(range(-1024,1025),m)
            a = [[(x/1024)**l for l in range(n)] for x in xs]
        if g==2 or (g in (5,6) and j%4<2):
            power = (52+j%18 if op=="solve" else 23+j%24)
            if m>=n:
                for row in a:
                    row[-1] *= 2.**-power
            else:
                a[-1] = [x*2.**-power for x in a[-1]]
        if g==3 and op=="lstsq":
            # A cutoff at, above or below the last singular value.
            a = [[0.]*n for _ in range(m)]
            scale = r.randint(65536,128000)/131072
            for l in range(min(m,n)):
                a[l][l] = scale*2.**(-l)
            args["tol"] = a[min(m,n)-1][min(m,n)-1]*[1.,1.25,0.75][j%3]
        if op=="svd":
            args["mode"]="values"
        else:
            b = [[v() for _ in range(1+j%3)] for _ in range(m)]
            if op=="solve":
                args["fallback"]="exact"
            elif g==2 or (g in (5,6) and j%4<2):
                args["tol"]=2.**-12
            elif g==3 and j%4==0:
                b[min(m,n)-1] = [0.]*len(b[0])
            args["b" if op=="solve" else "B"] = dense(b if j%3 else [x[0] for x in b])
        args["A"] = dense(a)
    return dict(id=f"p8-{op}-{i+1:03}",op=op,group=GROUPS[g],reference=meta,
                params=dict(name=OPS[op],arguments=args))


if __name__=="__main__":
    rows = [make(op,i) for op in OPS for i in range(168)]
    old = {key(json.loads(line)) for path in (PANEL,OUTPUT,P7) for line in path.read_bytes().splitlines()}
    inputs = {key(row) for row in rows}
    if len(inputs)!=1008 or inputs & old:
        raise ValueError("Duplicate inputs")
    data = b"".join(json.dumps(row,separators=(",",":")).encode()+b"\n" for row in rows)
    with DEST.open("xb") as f:
        f.write(data)
    print(len(rows),len(data),hashlib.sha256(data).hexdigest())
