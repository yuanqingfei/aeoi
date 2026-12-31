"""P9 input-only generator for control.lti.poles_zeros. Never query the solver, a reference or a model."""
from fractions import Fraction as F
import hashlib
import json
from pathlib import Path
import random

DEST = Path("eval/reliability/p9-poles-240.jsonl")
GROUPS = ("tf-dense", "tf-cascade", "tf-cluster", "tf-boundary", "tf-large",
          "ss-dense", "ss-network", "ss-modal", "ss-nonnormal", "guard")
TARGETS = (1e-9, 1e-12, 1e-14, 2e-15, 5e-16, 2e-16, 1e-16, 0.)


def mul(a, b):
    out = [type(a[0])(0)]*(len(a)+len(b)-1)
    for i, x in enumerate(a):
        for j, y in enumerate(b):
            out[i+j] += x*y
    return out


def mat(rows):
    return dict(dtype="f64", shape=[len(rows), len(rows[0])], data=[float(v) for r in rows for v in r])


def chain(r, n):
    # Uniform grounded RC ladder: negative definite tridiagonal.
    b = r.randint(257, 8001)/4096
    d = -2*b-r.randint(17, 6001)/4096
    return [[d if x == y else b if abs(x-y) == 1 else 0. for y in range(n)] for x in range(n)]


def make(g, j):
    r = random.Random(f"p9-5e9e9ab/{g}/{j}")
    name = GROUPS[g]
    ts = 0.
    meta = {}

    def v(scale=4096):
        return r.randint(-8189, 8189)/scale

    den = a = None
    if name == "tf-dense":
        den = [r.choice((1., 3., -5., .7))]+[v() for _ in range(r.randint(3, 13))]
        den[-1] = r.randint(1, 4001)/1024
        if j % 6 == 0:
            den = [0.]+den
        ts = (0., .05)[j % 2]
    elif name == "tf-cascade":
        den = [1.]
        for _ in range(1+j % 6):
            w, z = 10**r.uniform(-1, 3), r.uniform(.01, .9)
            den = mul(den, [1., 2*z*w, w*w])
        if j % 2:
            den = mul(den, [r.uniform(.001, 2), 1.])
    elif name == "tf-cluster":
        c = F(-r.randrange(129, 1023, 2), 256)
        d = F(0) if j % 3 == 0 else F(1, 2**(6+j % 9))
        factors = [c-d, c+d, F(-r.randint(9, 31), 4)]+([c] if j % 6 == 0 else [])
        p = [F(1)]
        for z in factors:
            p = mul(p, [F(1), -z])
        if any(F(float(x)) != x for x in p):
            raise ValueError("Coefficients must be exact")
        den, meta = list(map(float, p)), dict(factors=list(map(float, factors)))
    elif name == "tf-boundary":
        if j % 3 == 0:
            den = mul([1., r.uniform(.1, 9), r.uniform(.5, 30)], [1.]+[0.]*(1+j % 2))
        elif j % 3 == 1:
            # Lightly damped or slightly unstable pair around w.
            w, e = r.uniform(.5, 40), r.choice((-1, 1))*2.**-r.randint(20, 54)
            den = mul([1., 2*e*w, w*w], [1., r.uniform(.2, 5)])
        else:
            ts = .01
            q = 1+r.choice((-1, 1))*2.**-r.randint(20, 52)
            den = mul([1., -2*q*r.uniform(-.95, .95), q*q], [1., -r.uniform(-.8, .8)])
    elif name == "tf-large":
        # Comb-type discrete recursion Q(z^k).
        ts, s, k = .001, 1+j % 4, r.randint(13, 28)
        ys = [r.randint(5, 27)/32, -r.randint(33, 61)/64, r.randint(29, 31)/32, -r.randint(3, 15)/32][:s]
        q = [1.]
        for y in ys:
            q = mul(q, [1., -y])
        den = [0.]*(k*s+1)
        den[::k] = q
        meta = dict(rings=ys, k=k)
    elif name == "ss-dense":
        n = r.randint(3, 14)
        a = [[v() for _ in range(n)] for _ in range(n)]
        ts = (0., .1)[j % 2]
    elif name == "ss-network":
        n = r.randint(9, 30) if j % 2 else r.randint(31, 101)
        a, meta = chain(r, n), dict(chain=True)
    elif name == "ss-modal":
        # Permuted decoupled oscillators, nonsymmetric overall.
        n = 2*(r.randint(3, 11) if j % 3 else r.randint(13, 24))
        ids = r.sample(range(n), n)
        a, parts = [[0.]*n for _ in range(n)], []
        for x, y in zip(ids[::2], ids[1::2]):
            w = r.uniform(.3, 60)
            a[x][y], a[y][x], a[y][y] = 1., -w*w, -2*r.uniform(.002, .3)*w
            parts.append([x, y])
        meta = dict(blocks=parts)
    elif name == "ss-nonnormal":
        if j % 2:
            n = r.randint(4, 14)
            x = -r.randint(65, 3999)/1024
            a = [[0. if q < p else x-p*2.**(-10-j) if p == q else 16*v() for q in range(n)] for p in range(n)]
            meta = dict(triangular=True)
        else:
            # Controllable canonical form of a cascade: same poles as its denominator.
            p = [1.]
            for _ in range(2+j % 5):
                w = 10**r.uniform(-1, 2)
                p = mul(p, [1., 2*r.uniform(.05, .9)*w, w*w])
            n = len(p)-1
            a = [[-c for c in p[1:]]]+[[float(q == i) for q in range(n)] for i in range(n-1)]
            meta = dict(companion=p)
    elif j < 6:
        pair = [-r.uniform(.1, 5), r.uniform(.1, 9)]
        system = dict(kind="zpk", z=[[-r.uniform(1, 9), 0.]], p=[pair, [pair[0], -pair[1]]], k=r.uniform(.1, 5), ts=0.)
        meta = dict(unsupported=True)
    elif j < 12:
        system = dict(kind="tf", num=[[[r.uniform(1, 9)], [r.uniform(1, 9)]]],
                      den=[[[1., r.uniform(.1, 9)], [1., r.uniform(.1, 9), r.uniform(.1, 9)]]], ts=0.)
        meta = dict(unsupported=True)
    elif j < 16:
        system = dict(kind="tf", num=[r.uniform(1, 9)], den=[r.uniform(1, 9)], ts=0.)
        meta = dict(no_poles=True)
    else:
        a, meta = chain(r, (24, 25, 64, 65, 127, 128, 129, 140)[j-16]), dict(chain=True)

    if den is not None:
        system = dict(kind="tf", num=[r.uniform(.5, 20)], den=den, ts=ts)
    elif a is not None:
        n = len(a)
        # D = 1 keeps the normal rank full, so zeros are always defined.
        system = dict(kind="ss", A=mat(a), B=mat([[v()] for _ in range(n)]), C=mat([[v() for _ in range(n)]]),
                      D=mat([[1.]]), ts=ts)
    args = dict(system=system, dcgain=bool(j % 2), target_relative_error=TARGETS[(3*j+g) % 8])
    return dict(id=f"p9-{name}-{j+1:02}", op="poles", group=name, reference=meta,
                params=dict(name="control.lti.poles_zeros", arguments=args))


if __name__ == "__main__":
    rows = [make(g, j) for g in range(len(GROUPS)) for j in range(24)]
    if len({json.dumps(r["params"]["arguments"]["system"]) for r in rows}) != 240:
        raise ValueError("Duplicate inputs")
    data = b"".join(json.dumps(r, separators=(",", ":")).encode()+b"\n" for r in rows)
    with DEST.open("xb") as f:
        f.write(data)
    print(len(rows), len(data), hashlib.sha256(data).hexdigest())
