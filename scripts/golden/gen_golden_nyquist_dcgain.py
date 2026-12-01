"""Golden cases and examples for control.lti.nyquist and control.lti.dcgain (spec v0.4.36, 10.54 – 10.55).

nyquist — references: python-control 0.10.2 (G evaluated by its __call__ at s = jω / z = e^{jωts}; the stability count
  from nyquist_response(...).count with the default contour). THESE ARE python-control REFERENCES, NOT MATLAB OUTPUTS.
  VALIDATED before storing (V-11), with criteria independent of python-control:
  * every response point is re-evaluated at 50 digits with mpmath from the request (rational / zpk / (sI − A)⁻¹ by mpmath
    LU); the python-control value must agree to 1e-12 relative (the stored value is the mpmath one, rounded to f64);
  * P and Z are counted from 50-digit mpmath roots (mp.polyroots of den and num + den; for ss the eigenvalues of A and of
    A − B(1 + D)⁻¹C), and python-control's count must equal Z − P (argument principle vs root counting). Roots that are not
    exactly on the boundary must be ≥ 1e-6 away from it (no case near the NQ-2 threshold).
dcgain — truth: exact rational arithmetic (fractions.Fraction on the binary64 inputs) and mpmath, following D-2 / DG-2:
  tf with the exact s^k cancellation; zpk with exact cancellation at s0; ss by exact Gaussian elimination, or per channel
  by exact characteristic polynomials (Faddeev–LeVerrier) with exact cancellation of (s − s0)^k when A − s0·I is
  singular. Cross-check (V-11): python-control dcgain agrees to 1e-12 where it is defined; the cases where python-control
  differs by design (0/0 after exact cancellation: python-control NaN; singular A MIMO: python-control Inf in every
  channel) are marked "python_control_differs". Golden store: golden/mpmath/control.lti.dcgain/0.4.0 (V-3).
"""
import hashlib, json, os, platform, shutil, warnings
from fractions import Fraction as Fr
import numpy as np, scipy, control as ct
import mpmath as mp

warnings.simplefilter("ignore")
mp.mp.dps = 50
SEED = 20261201
rng = np.random.default_rng(SEED)
VER = "0.4.0"
ENV_NY = {"engine": "python-control", "python_control": ct.__version__, "scipy": scipy.__version__, "numpy": np.__version__, "mpmath": mp.__version__,
          "python": platform.python_version(), "seed": SEED,
          "note": "points: python-control __call__, validated and replaced by 50-digit mpmath values; count: python-control nyquist_response, validated by 50-digit root counting (Z − P); NOT MATLAB output"}
ENV_DC = {"engine": "mpmath", "mpmath": mp.__version__, "python_control": ct.__version__, "numpy": np.__version__, "python": platform.python_version(), "seed": SEED,
          "note": "exact rational arithmetic (fractions) / mpmath following D-2; cross-checked with python-control where it is defined; NOT MATLAB output"}


def canon(o):
    return json.dumps(o, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


class Saver:
    def __init__(self, engine, op, env):
        self.op, self.env, self.count = op, env, 0
        self.dir = f"golden/{engine}/{op}/{VER}"
        shutil.rmtree(self.dir, ignore_errors=True); os.makedirs(self.dir)

    def save(self, family, request, expected=None, expected_error=None, extra=None):
        case = {"spec": "aeoi/0.4", "operator": self.op, "operator_version": VER, "case_family": family, "request": request, "reference_env": self.env}
        if expected is not None: case["expected"] = expected
        if expected_error is not None: case["expected_error"] = expected_error
        if extra: case.update(extra)
        h = hashlib.sha256(canon(case).encode()).hexdigest()[:12]
        json.dump(case, open(f"{self.dir}/{family}_{h}.json", "w"), indent=1, ensure_ascii=False, allow_nan=False)
        self.count += 1


def M(a):
    a = np.atleast_2d(np.asarray(a, dtype=float))
    return {"dtype": "f64", "shape": list(a.shape), "data": [float(x) for x in a.flatten(order="C")]}


def MF(a):
    a = np.atleast_2d(np.asarray(a, dtype=float))
    return {"dtype": "f64", "shape": list(a.shape), "data": [float(x) for x in a.flatten(order="F")]}


def nf(x):
    x = float(x)
    return "NaN" if np.isnan(x) else ("Inf" if x == np.inf else ("-Inf" if x == -np.inf else x))


def tf_sys(num, den, ts=0.0):
    return {"kind": "tf", "num": [float(x) for x in num], "den": [float(x) for x in den], "ts": ts, "time_unit": "s"}


def zpk_sys(z, p, k, ts=0.0):
    return {"kind": "zpk", "z": [[float(c.real), float(c.imag)] for c in z], "p": [[float(c.real), float(c.imag)] for c in p], "k": float(k), "ts": ts, "time_unit": "s"}


def ss_sys(A, B, C, D, ts=0.0, mf=False):
    f = MF if mf else M
    return {"kind": "ss", "A": f(A), "B": f(B), "C": f(C), "D": f(D), "ts": ts, "time_unit": "s"}


def ct_of(sysd):
    ts = sysd.get("ts", 0.0) or 0
    if sysd["kind"] == "tf":
        return ct.tf(sysd["num"], sysd["den"], ts) if ts else ct.tf(sysd["num"], sysd["den"])
    if sysd["kind"] == "zpk":
        z = [complex(*c) for c in sysd["z"]]; p = [complex(*c) for c in sysd["p"]]
        return ct.zpk(z, p, sysd["k"], ts) if ts else ct.zpk(z, p, sysd["k"])
    A, B, C, D = (np.array(sysd[k]["data"]).reshape(sysd[k]["shape"]) for k in "ABCD")
    return ct.ss(A, B, C, D, ts) if ts else ct.ss(A, B, C, D)


def mat_of(sysd, k):
    return np.array(sysd[k]["data"], dtype=float).reshape(sysd[k]["shape"])


# ------------------------------------------------------------------ mpmath evaluation and root counting
def mp_eval(sysd, s):
    """G(s) at 50 digits, matrix [ny][nu] of mpc."""
    if sysd["kind"] == "tf":
        n = mp.polyval([mp.mpf(c) for c in sysd["num"]], s); d = mp.polyval([mp.mpf(c) for c in sysd["den"]], s)
        return [[n / d]]
    if sysd["kind"] == "zpk":
        v = mp.mpf(sysd["k"])
        for c in sysd["z"]: v *= s - mp.mpc(*c)
        for c in sysd["p"]: v /= s - mp.mpc(*c)
        return [[v]]
    A, B, C, D = (mp.matrix(mat_of(sysd, k).tolist()) for k in "ABCD")
    n = A.rows
    if n == 0:
        return [[D[i, j] for j in range(D.cols)] for i in range(D.rows)]
    Msi = mp.eye(n) * s - A
    X = mp.inverse(Msi) * B
    G = C * X + D
    return [[G[i, j] for j in range(G.cols)] for i in range(G.rows)]


def mp_roots(coeffs):
    c = [mp.mpf(x) for x in coeffs]
    while len(c) > 1 and c[0] == 0: c = c[1:]
    nz = 0
    while len(c) > 1 and c[-1] == 0: c = c[:-1]; nz += 1
    r = [mp.mpc(0)] * nz
    if len(c) > 1:
        r += list(mp.polyroots(c, maxsteps=500, extraprec=400))
    return r


def mp_eigs(A):
    if A.size == 0: return []
    E, _ = mp.eig(mp.matrix(A.tolist()))
    return list(E)


def loop_roots(sysd):
    """(open-loop poles, closed-loop roots) at 50 digits for a SISO system (independent of ss2tf)."""
    if sysd["kind"] == "tf":
        num, den = sysd["num"], sysd["den"]
        L = max(len(num), len(den)); nn = [0.0] * (L - len(num)) + list(num); dd = [0.0] * (L - len(den)) + list(den)
        return mp_roots(den), mp_roots([a + b for a, b in zip(nn, dd)])
    if sysd["kind"] == "zpk":
        p = [mp.mpc(*c) for c in sysd["p"]]; z = [mp.mpc(*c) for c in sysd["z"]]
        # den = Π(s − p), num = k Π(s − z): expand at 50 digits
        def expand(rs):
            c = [mp.mpc(1)]
            for r in rs:
                c = [a - r * b for a, b in zip(c + [0], [0] + c)]
            return c
        dd = expand(p); nn = [mp.mpf(sysd["k"]) * x for x in expand(z)]
        nn = [mp.mpc(0)] * (len(dd) - len(nn)) + nn
        cl = [a + b for a, b in zip(nn, dd)]
        cl = [mp.re(x) for x in cl]
        return p, list(mp.polyroots(cl, maxsteps=500, extraprec=400)) if len(cl) > 1 else []
    A, B, C, D = (mat_of(sysd, k) for k in "ABCD")
    # closed loop A − B(1 + D)⁻¹C at 50 digits
    Am, Bm, Cm = mp.matrix(A.tolist()), mp.matrix(B.tolist()), mp.matrix(C.tolist())
    Acl = Am - Bm * Cm / (1 + mp.mpf(D[0, 0]))
    return mp_eigs(A), list(mp.eig(Acl)[0]) if A.size else []


def classify(roots, disc, exact_boundary_ok=True):
    """(outside, boundary) counts; asserts no root within (0, 1e-6] of the boundary unless exactly on it."""
    out = bnd = 0
    for r in roots:
        dist = (abs(r) - 1) if disc else mp.re(r)
        if abs(dist) <= mp.mpf(10) ** -30 * max(1, abs(r)):
            bnd += 1
        else:
            assert abs(dist) > 1e-6 * max(1, float(abs(r))), f"root {r} within 1e-6 of the boundary"
            out += dist > 0
    return out, bnd


# ================================================================== nyquist
def ny_case(sv, family, sysd, w, unit="rad/s", grid=None, expect_warning=None, extra=None):
    req = {"system": sysd, "frequency": grid or {"mode": "explicit", "values": [float(x) for x in w], "unit": unit}}
    ts = sysd.get("ts", 0.0) or 0.0
    wr = np.asarray(w, dtype=float) * (2 * np.pi if unit == "Hz" else 1.0)
    sysc = ct_of(sysd)
    xs = np.exp(1j * wr * ts) if ts else 1j * wr
    pc = np.asarray(sysc(xs, squeeze=False)).reshape(sysc.noutputs, sysc.ninputs, len(wr))
    ny, nu = pc.shape[0], pc.shape[1]
    re, im = [], []
    for i in range(ny):
        for j in range(nu):
            for k, x in enumerate(xs):
                s = mp.exp(mp.mpc(0, 1) * mp.mpf(float(wr[k])) * mp.mpf(ts)) if ts else mp.mpc(0, wr[k])
                g = mp_eval(sysd, s)[i][j]
                gv = complex(g)
                assert abs(pc[i, j, k] - gv) <= 1e-12 * max(abs(gv), 1e-300) + 1e-300, (family, k, pc[i, j, k], gv)
                re.append(float(mp.re(g))); im.append(float(mp.im(g)))
    # per-point conditioning factor for the comparison (same as bode's CF-6 rule): κ = 1 + |s| / min_p |s − p|
    if sysd["kind"] == "tf": ol = mp_roots(sysd["den"])
    elif sysd["kind"] == "zpk": ol = [mp.mpc(*c) for c in sysd["p"]]
    else: ol = mp_eigs(mat_of(sysd, "A"))
    kappa = []
    for k in range(len(wr)):
        s = mp.exp(mp.mpc(0, 1) * mp.mpf(float(wr[k])) * mp.mpf(ts)) if ts else mp.mpc(0, wr[k])
        kappa.append(float(1 + abs(s) / min(abs(s - p) for p in ol)) if ol else 1.0)
    e = {"w": [float(x) for x in wr], "shape": [ny, nu, len(wr)], "real": re, "imag": im, "kappa": kappa}
    if ny * nu == 1:
        disc = ts > 0
        poles, clr = loop_roots(sysd)
        P, bnd = classify(poles, disc)
        Z, zb = classify(clr, disc)
        # NQ-2: stable = every closed-loop root strictly inside and not on the boundary
        cl_stable = Z == 0 and zb == 0
        if zb:
            e.update(encirclements=None, closed_loop_unstable_poles=None)
        else:
            cnt = ct.nyquist_response(sysc, warn_encirclements=False, warn_nyquist=False).count
            assert int(cnt) == Z - P, (family, cnt, Z, P)
            e.update(encirclements=int(cnt), closed_loop_unstable_poles=int(Z))
        e.update(open_loop_unstable_poles=int(P), boundary_poles=int(bnd), closed_loop_stable=bool(cl_stable))
    else:
        e.update(encirclements=None, open_loop_unstable_poles=None, closed_loop_unstable_poles=None, closed_loop_stable=None, boundary_poles=None)
    x = dict(extra or {})
    if expect_warning: x["expect_warning"] = expect_warning
    sv.save(family, req, e, extra=x)
    return req, e


def stable_poly(n):
    """real polynomial with roots in the open left half plane, away from the axis"""
    roots = []
    while len(roots) < n:
        if n - len(roots) >= 2 and rng.random() < 0.5:
            a, b = -rng.uniform(0.2, 3), rng.uniform(0.3, 4); roots += [complex(a, b), complex(a, -b)]
        else:
            roots.append(complex(-rng.uniform(0.2, 4), 0))
    return np.real(np.poly(roots))


def wgrid(lo=-2, hi=2, n=12):
    return np.round(np.logspace(lo, hi, n), 12)


def nyquist_cases():
    op = "control.lti.nyquist"
    sv = Saver("python-control", op, ENV_NY)
    # stable open loop, random gains (some closed loops unstable)
    for t in range(10):
        n = int(rng.integers(1, 5))
        den = stable_poly(n); num = np.round(rng.normal(size=int(rng.integers(1, n + 1))), 6) * float(rng.choice([0.5, 2, 6, 20]))
        try:
            ny_case(sv, "siso_stable_open_loop", tf_sys(num, den), wgrid())
        except AssertionError as ex:
            print("skip", ex)
    # open-loop unstable plants
    for num, den in [([2.0], [1.0, -1.0]), ([0.5], [1.0, -1.0]), ([4.0, 2.0], [1.0, -1.0, 2.0]), ([10.0, 10.0], [1.0, 1.0, -2.0]),
                     ([3.0], [1.0, 2.0, -1.0, -2.0]), ([1.0, 3.0], [1.0, -2.0, 5.0])]:
        ny_case(sv, "siso_unstable_open_loop", tf_sys(num, den), wgrid())
    # closed loop unstable by gain (third-order lag, critical gain 8)
    for k in [4.0, 7.5, 9.0, 30.0]:
        ny_case(sv, "gain_sweep_third_order", tf_sys([k], [1.0, 3.0, 3.0, 1.0]), wgrid())
    # integrators and imaginary-axis poles (indented, not in P)
    for num, den in [([1.0], [1.0, 1.0, 0.0]), ([5.0], [1.0, 3.0, 2.0, 0.0]), ([1.0, 1.0], [1.0, 0.0, 0.0]), ([1.0, 2.0], [1.0, 1.0, 4.0, 0.0]),
                     ([1.0], [1.0, 1.0, 1.0, 1.0]), ([20.0], [1.0, 5.0, 4.0, 0.0])]:
        ny_case(sv, "imag_axis_poles", tf_sys(num, den), [0.05, 0.3, 0.7, 1.5, 3.0, 10.0])
    # zpk
    ny_case(sv, "zpk", zpk_sys([complex(-3, 0)], [complex(-1, 2), complex(-1, -2), complex(0.5, 0)], 4.0), wgrid())
    ny_case(sv, "zpk", zpk_sys([], [complex(-1, 0), complex(-2, 0), complex(0, 0)], 2.0), wgrid())
    ny_case(sv, "zpk", zpk_sys([complex(-1, 1), complex(-1, -1)], [complex(-0.5, 3), complex(-0.5, -3), complex(-4, 0)], 1.5), wgrid())
    # ss SISO
    for t in range(4):
        n = int(rng.integers(2, 5))
        A = rng.normal(size=(n, n)); A -= (np.max(np.linalg.eigvals(A).real) + rng.uniform(-0.6, 0.8)) * np.eye(n)
        B = rng.normal(size=(n, 1)); C = rng.normal(size=(1, n)); D = np.array([[float(rng.choice([0.0, 0.3]))]])
        try:
            ny_case(sv, "ss_siso", ss_sys(A, B, C, D), wgrid())
        except AssertionError as ex:
            print("skip", ex)
    # discrete
    for num, den, ts in [([0.5], [1.0, -1.0], 0.1), ([3.0], [1.0, -1.5], 0.1), ([0.2, 0.1], [1.0, -1.2, 0.5], 0.05), ([1.0], [1.0, -0.5, 0.0], 1.0),
                         ([0.8, 0.4], [1.0, 0.2, -0.6], 0.2), ([2.5], [1.0, -0.3, 0.02], 0.5)]:
        ny_case(sv, "discrete", tf_sys(num, den, ts), np.round(np.linspace(0.05, np.pi / ts * 0.98, 8), 10))
    # Hz input
    ny_case(sv, "hz_unit", tf_sys([4.0], [1.0, 1.2, 4.0]), [0.05, 0.2, 1.0], unit="Hz")
    # MIMO: points only
    A = np.array([[-1.0, 0.5], [0.0, -2.0]]); B = np.eye(2); C = np.array([[1.0, 0.0], [1.0, 1.0]])
    ny_case(sv, "mimo_points_only", ss_sys(A, B, C, np.zeros((2, 2))), wgrid(n=6), expect_warning="W.DOMAIN.NYQUIST_COUNT_UNAVAILABLE")
    # closed-loop root on the axis: the curve passes through −1 (count undefined)
    ny_case(sv, "critical_point", tf_sys([1.0], [1.0, 0.0, 1.0]), [0.1, 0.5, 2.0], expect_warning="W.DOMAIN.NYQUIST_COUNT_UNAVAILABLE")
    ny_case(sv, "critical_point", tf_sys([1.0], [1.0, 0.0, 0.0]), [0.1, 0.5, 2.0], expect_warning="W.DOMAIN.NYQUIST_COUNT_UNAVAILABLE")
    # memory order
    A3 = np.array([[0.0, 1.0, 0.0], [0.0, 0.0, 1.0], [-6.0, -11.0, -6.0]]); B3 = np.array([[0.0], [0.0], [1.0]]); C3 = np.array([[10.0, 2.0, 0.0]])
    bad = {"system": ss_sys(A3, B3, C3, np.zeros((1, 1)), mf=True), "frequency": {"mode": "explicit", "values": [float(x) for x in wgrid(n=8)], "unit": "rad/s"}}
    ny_case(sv, "memory_order_nonsymmetric", ss_sys(A3, B3, C3, np.zeros((1, 1))), wgrid(n=8), extra={"column_major_mistake_request": bad})
    # errors
    sv.save("improper_reject", {"system": tf_sys([1.0, 0.0, 0.0], [1.0, 1.0]), "frequency": {"mode": "explicit", "values": [1.0], "unit": "rad/s"}}, expected_error="E.DOMAIN.IMPROPER_SYSTEM")
    sv.save("above_nyquist", {"system": tf_sys([0.5], [1.0, -0.5], 0.1), "frequency": {"mode": "explicit", "values": [1.0, 40.0], "unit": "rad/s"}}, expected_error="E.DOMAIN.ABOVE_NYQUIST")
    sv.save("grid_not_increasing", {"system": tf_sys([1.0], [1.0, 1.0]), "frequency": {"mode": "explicit", "values": [1.0, 0.5], "unit": "rad/s"}}, expected_error="E.VALIDATION.GRID")
    sv.save("pole_on_grid", {"system": tf_sys([1.0], [1.0, 0.0, 1.0]), "frequency": {"mode": "explicit", "values": [0.5, 1.0], "unit": "rad/s"}}, expected_error="E.NUMERICAL.POLE_ON_GRID")
    print(op, sv.count)


# ================================================================== dcgain (exact)
def fr_polyval(c, x):
    v = Fr(0)
    for a in c: v = v * x + Fr(a)
    return v


def fr_div_root(c, x):
    """synthetic division of c (Fraction, descending) by (s − x): (quotient, remainder)"""
    q, v = [], Fr(0)
    for a in c:
        v = v * x + a; q.append(v)
    return q[:-1], q[-1]


def fr_limit(num, den, s0):
    """lim_{s→s0⁺} num/den with exact cancellation of (s − s0) factors; returns float or ±inf (0/0 impossible here)"""
    n, d = [Fr(a) for a in num], [Fr(a) for a in den]
    while all(a == 0 for a in n[:-1]) and len(n) > 1 and n[-1] == 0: n = n[:-1]
    if all(a == 0 for a in n):
        return 0.0
    kn = kd = 0
    while len(n) > 1:
        q, r = fr_div_root(n, Fr(s0))
        if r != 0: break
        n = q; kn += 1
    while len(d) > 1:
        q, r = fr_div_root(d, Fr(s0))
        if r != 0: break
        d = q; kd += 1
    nv, dv = fr_polyval(n, Fr(s0)), fr_polyval(d, Fr(s0))
    if kn > kd: return 0.0
    if kn == kd: return float(nv / dv)
    return float("inf") if nv / dv > 0 else float("-inf")      # (s − s0)^(kd−kn) > 0 for s > s0


def fr_charpoly(A):
    """Faddeev–LeVerrier, exact: det(sI − A) descending"""
    n = len(A)
    Mk = [[Fr(0)] * n for _ in range(n)]
    c = [Fr(1)]
    I = [[Fr(int(i == j)) for j in range(n)] for i in range(n)]
    for k in range(1, n + 1):
        AM = [[sum(A[i][l] * Mk[l][j] for l in range(n)) for j in range(n)] for i in range(n)]
        Mk = [[AM[i][j] + c[-1] * I[i][j] for j in range(n)] for i in range(n)]
        AMk = [[sum(A[i][l] * Mk[l][j] for l in range(n)) for j in range(n)] for i in range(n)]
        c.append(-sum(AMk[i][i] for i in range(n)) / k)
    return c


def fr_solve(Mx, B):
    n = len(Mx); m = len(B[0])
    a = [list(Mx[i]) + list(B[i]) for i in range(n)]
    for col in range(n):
        piv = next((r for r in range(col, n) if a[r][col] != 0), None)
        if piv is None: return None
        a[col], a[piv] = a[piv], a[col]
        for r in range(n):
            if r != col and a[r][col] != 0:
                f = a[r][col] / a[col][col]
                a[r] = [x - f * y for x, y in zip(a[r], a[col])]
    return [[a[i][n + j] / a[i][i] for j in range(m)] for i in range(n)]


def dc_truth(sysd):
    ts = sysd.get("ts", 0.0) or 0.0
    s0 = 1 if ts > 0 else 0
    if sysd["kind"] == "tf":
        num, den = sysd["num"], sysd["den"]
        if ts == 0:
            n, d = list(num), list(den)
            while len(n) > 1 and len(d) > 1 and n[-1] == 0 and d[-1] == 0: n.pop(); d.pop()
            nv, dv = fr_polyval(n, Fr(0)), fr_polyval(d, Fr(0))
        else:
            nv, dv = fr_polyval(num, Fr(1)), fr_polyval(den, Fr(1))      # D-2: no cancellation of (z − 1) in tf
        if dv != 0: return [[float(nv / dv)]]
        if nv != 0: return [[float("inf") if nv > 0 else float("-inf")]]
        return [[float("nan")]]
    if sysd["kind"] == "zpk":
        z = [complex(*c) for c in sysd["z"]]; p = [complex(*c) for c in sysd["p"]]; k = Fr(sysd["k"])
        at = lambda r: r == complex(s0, 0)
        nz0, np0 = sum(map(at, z)), sum(map(at, p))
        def prod(rs):
            v = Fr(1); seen = list(rs)
            for r in seen:
                if r.imag == 0: v *= Fr(s0) - Fr(r.real)
                elif r.imag > 0: v *= (Fr(s0) - Fr(r.real)) ** 2 + Fr(r.imag) ** 2
            return v
        v = k * prod([r for r in z if not at(r)]) / prod([r for r in p if not at(r)])
        if nz0 > np0 or k == 0: return [[0.0]]
        if nz0 == np0: return [[float(v)]]
        return [[float("inf") if v > 0 else float("-inf")]]
    A, B, C, D = (mat_of(sysd, kk) for kk in "ABCD")
    n = A.shape[0]
    if n == 0: return D.tolist()
    Af = [[Fr(x) for x in row] for row in A]
    Mx = [[(Fr(s0) if i == j else Fr(0)) - Af[i][j] for j in range(n)] for i in range(n)]
    X = fr_solve(Mx, [[Fr(x) for x in row] for row in B])
    if X is not None:
        G = [[float(sum(Fr(C[i, l]) * X[l][j] for l in range(n)) + Fr(D[i, j])) for j in range(B.shape[1])] for i in range(C.shape[0])]
        return G
    den = fr_charpoly(Af)
    G = []
    for i in range(C.shape[0]):
        row = []
        for j in range(B.shape[1]):
            Abc = [[Af[r][c] - Fr(B[r, j]) * Fr(C[i, c]) for c in range(n)] for r in range(n)]
            pc = fr_charpoly(Abc)
            num = [a + (Fr(D[i, j]) - 1) * b for a, b in zip(pc, den)]
            row.append(fr_limit(num, den, s0))
        G.append(row)
    return G


def dc_case(sv, family, sysd, expect_warning=None, pc_differs=None):
    g = dc_truth(sysd)
    gf = np.array(g, dtype=float)
    pcv = np.atleast_2d(np.asarray(ct.dcgain(ct_of(sysd)), dtype=float))
    if pc_differs is None:
        for a, b in zip(gf.ravel(), pcv.ravel()):
            if np.isfinite(a):
                assert abs(a - b) <= 1e-12 * max(1.0, abs(a)), (family, a, b)
            else:
                assert (np.isnan(a) and np.isnan(b)) or a == b, (family, a, b)
    x = {}
    if expect_warning: x["expect_warning"] = expect_warning
    if pc_differs: x["python_control_differs"] = {"python_control": [nf(v) for v in pcv.ravel()], "why": pc_differs}
    req = {"system": sysd}
    e = {"dcgain": [nf(v) for v in gf.ravel()], "shape": list(gf.shape), "evaluated_at": 1.0 if (sysd.get("ts", 0) or 0) > 0 else 0.0}
    sv.save(family, req, e, extra=x)
    return req, e


def dcgain_cases():
    op = "control.lti.dcgain"
    sv = Saver("mpmath", op, ENV_DC)
    for t in range(8):
        n = int(rng.integers(1, 5)); den = stable_poly(n); num = np.round(rng.normal(size=int(rng.integers(1, n + 2))), 6)
        dc_case(sv, "tf_continuous", tf_sys(num, den))
    for t in range(5):
        r = rng.uniform(-0.9, 0.9, size=int(rng.integers(1, 4))); den = np.real(np.poly(r)); num = np.round(rng.normal(size=len(den)), 6)
        dc_case(sv, "tf_discrete", tf_sys(num, den, float(rng.choice([0.01, 0.1, 1.0]))))
    dc_case(sv, "zpk", zpk_sys([complex(-3, 0)], [complex(-1, 2), complex(-1, -2)], 2.5))
    dc_case(sv, "zpk", zpk_sys([complex(0.5, 0)], [complex(0.2, 0.3), complex(0.2, -0.3)], 1.5, 0.1))
    dc_case(sv, "zpk", zpk_sys([complex(-1, 1), complex(-1, -1)], [complex(-2, 0), complex(-0.5, 0), complex(-4, 0)], -3.0))
    for t in range(6):
        n = int(rng.integers(1, 5)); ny, nu = int(rng.integers(1, 3)), int(rng.integers(1, 3))
        A = rng.normal(size=(n, n)); A -= (np.max(np.linalg.eigvals(A).real) + rng.uniform(0.3, 1.5)) * np.eye(n)
        dc_case(sv, "ss_nonsingular", ss_sys(A, rng.normal(size=(n, nu)), rng.normal(size=(ny, n)), np.round(rng.normal(size=(ny, nu)), 3)))
    Ad = np.array([[0.5, 0.2], [-0.1, 0.3]]); dc_case(sv, "ss_nonsingular", ss_sys(Ad, np.array([[1.0], [0.5]]), np.array([[1.0, -1.0]]), np.array([[0.1]]), 0.1))
    # integrators: ±Inf with the sign of the limit s → 0⁺ / z → 1⁺
    W_INF = "W.DOMAIN.INFINITE_DC_GAIN"
    dc_case(sv, "integrator", tf_sys([1.0], [1.0, 1.0, 0.0]), W_INF)
    dc_case(sv, "integrator", tf_sys([-2.0, 1.0], [1.0, 3.0, 0.0, 0.0]), W_INF)
    dc_case(sv, "integrator", zpk_sys([], [complex(0, 0), complex(-1, 0)], -2.0), W_INF)
    dc_case(sv, "integrator", tf_sys([-1.0], [1.0, -1.0], 0.1), W_INF)
    dc_case(sv, "integrator", ss_sys(np.array([[0.0, 1.0], [0.0, -2.0]]), np.array([[0.0], [1.0]]), np.array([[3.0, 0.0]]), np.zeros((1, 1))), W_INF)
    # exact cancellation of s (D-2): finite; python-control returns NaN
    dc_case(sv, "exact_cancellation", tf_sys([1.0, 0.0], [1.0, 1.0, 0.0]), pc_differs="python-control evaluates num(0)/den(0) = 0/0 = NaN; D-2 removes the exact common factor s first")
    dc_case(sv, "exact_cancellation", tf_sys([2.0, 4.0, 0.0, 0.0], [1.0, 3.0, 2.0, 0.0, 0.0]), pc_differs="python-control 0/0 = NaN; exact common factor s² removed")
    # discrete tf 0/0 (no cancellation of (z − 1) in tf, D-2): NaN
    dc_case(sv, "undefined_discrete", tf_sys([1.0, -1.0], [1.0, -1.5, 0.5], 0.1), "W.DOMAIN.UNDEFINED_DC_GAIN")
    # singular A, MIMO: per-channel limits; python-control gives Inf in every channel
    dc_case(sv, "ss_singular_per_channel", ss_sys(np.array([[0.0, 0.0], [0.0, -1.0]]), np.eye(2), np.eye(2), np.zeros((2, 2))), W_INF,
            pc_differs="python-control returns Inf in every channel when A is singular; the (1,2), (2,1) channels are 0 and (2,2) is 1")
    dc_case(sv, "ss_singular_per_channel", ss_sys(np.array([[0.0, 0.0], [0.0, -1.0]]), np.array([[0.0], [1.0]]), np.array([[0.0, 1.0]]), np.zeros((1, 1))),
            pc_differs="python-control returns NaN (0/0 in its singular branch); the integrator is uncontrollable and unobservable, the gain is 1")
    # static gains
    dc_case(sv, "static", tf_sys([2.5], [1.0]))
    dc_case(sv, "static", {"kind": "ss", "A": {"dtype": "f64", "shape": [0, 0], "data": []}, "B": {"dtype": "f64", "shape": [0, 2], "data": []},
                           "C": {"dtype": "f64", "shape": [1, 0], "data": []}, "D": M([[1.5, -0.5]]), "ts": 0.0, "time_unit": "s"})
    # errors
    sv.save("improper_reject", {"system": tf_sys([1.0, 0.0, 0.0], [1.0, 1.0])}, expected_error="E.DOMAIN.IMPROPER_SYSTEM")
    sv.save("zero_denominator", {"system": tf_sys([1.0], [0.0])}, expected_error="E.VALIDATION.ZERO_DENOMINATOR")
    print(op, sv.count)


# ================================================================== examples
def W(op, name, obj):
    d = f"examples/{op}"; os.makedirs(d, exist_ok=True)
    json.dump(obj, open(f"{d}/{name}", "w"), indent=2, ensure_ascii=False, allow_nan=False); open(f"{d}/{name}", "a").write("\n")


def examples():
    op = "control.lti.nyquist"
    ref = {}
    # unstable plant 2/(s − 1) stabilised by unity feedback: P = 1, N = −1 (one counter-clockwise encirclement), Z = 0
    r1 = {"system": tf_sys([2.0], [1.0, -1.0]), "frequency": {"mode": "explicit", "values": [0.1, 0.5, 1.0, 2.0, 5.0, 10.0], "unit": "rad/s"}, "exec": {"request_id": "req-nyquist-001"}}
    W(op, "request.json", r1)
    # integrator plant 1/(s(s+1)): pole at s = 0 indented, P = 0, N = 0
    r2 = {"system": tf_sys([1.0], [1.0, 1.0, 0.0]), "frequency": {"mode": "logspace", "min": 0.1, "max": 10.0, "n": 5, "unit": "rad/s"}, "exec": {"request_id": "req-nyquist-002-integrator"}}
    W(op, "request.integrator.json", r2)
    W(op, "request.error.json", {"system": tf_sys([1.0], [1.0, 0.0, 1.0]), "frequency": {"mode": "explicit", "values": [0.5, 1.0, 2.0], "unit": "rad/s"}, "exec": {"request_id": "req-nyquist-003-pole-on-grid"}})
    for name, rq in [("request.json", r1), ("request.integrator.json", r2)]:
        sysc = ct_of(rq["system"])
        f = rq["frequency"]
        w = np.array(f["values"]) if f["mode"] == "explicit" else 10 ** (np.log10(f["min"]) + (np.log10(f["max"]) - np.log10(f["min"])) * np.arange(f["n"]) / (f["n"] - 1))
        g = np.asarray(sysc(1j * w)).ravel()
        ref[name] = {"w": w.tolist(), "real": g.real.tolist(), "imag": g.imag.tolist(),
                     "encirclements": int(ct.nyquist_response(sysc, warn_encirclements=False, warn_nyquist=False).count)}
    W(op, "reference.python-control.json", ref)
    op = "control.lti.dcgain"
    W(op, "request.json", {"system": tf_sys([1.0, 3.0], [1.0, 1.2, 4.0]), "exec": {"request_id": "req-dcgain-001"}})
    W(op, "request.integrator.json", {"system": tf_sys([-1.0], [1.0, 1.0, 0.0]), "exec": {"request_id": "req-dcgain-002-integrator"}})
    W(op, "request.ss_mimo.json", {"system": ss_sys(np.array([[-1.0, 0.5], [0.0, -2.0]]), np.eye(2), np.array([[1.0, 0.0], [1.0, 1.0]]), np.zeros((2, 2))), "exec": {"request_id": "req-dcgain-003-mimo"}})
    W(op, "request.error.json", {"system": tf_sys([1.0, 0.0, 0.0], [1.0, 1.0]), "exec": {"request_id": "req-dcgain-004-improper"}})
    ref = {}
    for name in ["request.json", "request.integrator.json", "request.ss_mimo.json"]:
        rq = json.load(open(f"examples/{op}/{name}"))
        ref[name] = {"dcgain": [nf(v) for v in np.atleast_2d(np.asarray(ct.dcgain(ct_of(rq["system"])), dtype=float)).ravel()],
                     "truth": [nf(v) for v in np.array(dc_truth(rq["system"]), dtype=float).ravel()]}
    W(op, "reference.python-control.json", ref)


if __name__ == "__main__":
    nyquist_cases()
    dcgain_cases()
    examples()
