"""Generate the fixed 108-case panel. No operator, reference or model calls."""
import hashlib
import json
from pathlib import Path
import random

OPS = {"inv":"linalg.matrix.inv", "solve":"linalg.system.solve",
       "lstsq":"linalg.system.lstsq", "eig":"linalg.decomp.eig",
       "svd":"linalg.decomp.svd", "roots":"fit.poly.roots"}
PANEL = Path(__file__).with_name("holdout-108.jsonl")


def dense(x):
    if isinstance(x[0], list):
        return dict(dtype="f64", shape=[len(x),len(x[0])], data=sum(x,[]))
    return dict(dtype="f64", shape=[len(x)], data=x)


def generate(op, i):
    r = random.Random(f"aeoi-accuracy-panel-01/{op}/{i}")
    n = 3+i%4
    big = i>=12
    target = [1e-8,1e-18,1e-16,1e-10,1e-20,5e-16][i%6]
    args = dict(target_relative_error=target)
    value = lambda: r.randint(-127,127)/32
    if op == "roots":
        if not big:
            p = [r.choice([-7,3,5])/8]+[value() for _ in range(n-1)]+[r.randint(1,50)/16]
            if i%4==0:
                p.extend([0,0])
            if i%4==1:
                p.insert(0,0)
        elif i%2:
            p = [1]+[0]*16+[-r.randint(2,10000)]
        else:
            center = r.randint(2,20)
            p = [1,-2*center,center**2-3*2**-42]
        args["p"] = dense(p)
        return args
    if op == "inv":
        n = 17 if big else n
        a = [[value() if abs(j-k)<=2 else 0 for k in range(n)] for j in range(n)]
        for j in range(n):
            a[j][j] += 13
        if i%3==0:
            a[-1] = [x+2**-20*y for x,y in zip(a[0],a[-1])]
    elif op in ("solve","lstsq"):
        m = 17 if big else n+(2 if i%2 else 0)
        if op=="lstsq" and i%3==0 and not big:
            m,n = n,n+2
        a = [[value() for _ in range(n)] for _ in range(m)]
        k = 1+i%2
        b = [[value() for _ in range(k)] for _ in range(m)]
        args["b" if op=="solve" else "B"] = dense(b if k>1 else [v[0] for v in b])
    elif op == "eig":
        if big and i%2==0:
            center = r.randint(1,40)/8
            a = [[center,1],[r.randint(2,30)*1e-25,center]]
        else:
            n = 17 if big else n
            a = [[value() if not big or abs(j-k)<=1 else 0 for k in range(n)] for j in range(n)]
            if big or i%2==0:
                a = [[a[min(j,k)][max(j,k)] for k in range(n)] for j in range(n)]
        args["vectors"] = i%3==0 and not big
    else:
        m = 17 if big else n+2
        a = [[value() for _ in range(n)] for _ in range(m)]
        if i%2:
            a = list(map(list,zip(*a)))
        args["mode"] = "values" if big else ["thin","values","full"][i%3]
    args["A"] = dense(a)
    return args


def panel():
    rows = [dict(id=f"{op}-{i+1:02}",op=op,params=dict(name=name,arguments=generate(op,i)))
            for op,name in OPS.items() for i in range(18)]
    inputs = [json.dumps(r["params"]["arguments"].get("A",r["params"]["arguments"].get("p")))
              for r in rows]
    if len(set(inputs))!=108:
        raise ValueError("Duplicate matrices or polynomials")
    return rows


if __name__=="__main__":
    data = "".join(json.dumps(r,separators=(",",":"))+"\n" for r in panel()).encode()
    with PANEL.open("xb") as out:
        out.write(data)
    print(hashlib.sha256(data).hexdigest())
