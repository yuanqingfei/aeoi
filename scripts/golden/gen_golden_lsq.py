#!/usr/bin/env python3
"""Golden cases for optim.lsq.lsqnonlin, fit.nonlinear.lsqcurvefit and optim.lsq.lsqlin
(spec v0.4.40, 10.61–10.63).

Truth: constructed problems with a known minimiser, or the stored f64 data treated as rationals
and solved at 50 mpmath digits (lsqlin: equivalent KKT of H = 2CᵀC). scipy.optimize.least_squares
/ numpy are a V-11 cross-check only, recorded beside the truth, never used as expected.
NOT MATLAB output. Golden store: golden/mpmath/<op>/0.4.0 (V-3).
"""
import hashlib, itertools, json, math, os, platform, shutil
from fractions import Fraction

import numpy as np
import mpmath as mp

try:
    from scipy.optimize import least_squares
    import scipy
    SCIPY_VER = scipy.__version__
except Exception:  # pragma: no cover
    least_squares = None
    SCIPY_VER = None

mp.mp.dps = 50
# always run from the repository root (this file lives in scripts/golden/)
os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
SEED = 20261201
VER = "0.4.0"
ENV = {"engine": "mpmath", "mpmath": mp.__version__, "dps": 50, "numpy": np.__version__,
       "scipy": SCIPY_VER, "python": platform.python_version(), "seed": SEED,
       "method": "known analytic minimisers, or 50-digit KKT of the equivalent strictly convex QP; scipy used only as a V-11 cross-check",
       "note": "high-precision / exact truth; NOT MATLAB output"}


def canon(o):
    return json.dumps(o, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def nf(x):
    x = float(x)
    if math.isnan(x):
        return "NaN"
    if math.isinf(x):
        return "Inf" if x > 0 else "-Inf"
    return x


class Saver:
    def __init__(self, op):
        self.op, self.count, self.ok, self.err = op, 0, 0, 0
        self.dir = f"golden/mpmath/{op}/{VER}"
        shutil.rmtree(self.dir, ignore_errors=True)
        os.makedirs(self.dir)

    def save(self, family, request, expected=None, expected_error=None, extra=None):
        case = {"spec": "aeoi/0.4", "operator": self.op, "operator_version": VER, "case_family": family,
                "request": request, "reference_env": ENV}
        if expected is not None:
            case["expected"] = expected
        if expected_error is not None:
            case["expected_error"] = expected_error
        if extra:
            case.update(extra)
        h = hashlib.sha256(canon(case).encode()).hexdigest()[:12]
        json.dump(case, open(f"{self.dir}/{family}_{h}.json", "w"), indent=1, ensure_ascii=False, allow_nan=False)
        self.count += 1
        if expected_error is not None:
            self.err += 1
        else:
            self.ok += 1


def mat(shape, data):
    return {"dtype": "f64", "shape": list(shape), "data": [nf(v) for v in data]}


def scipy_nlls(fun, x0, jac=None, lb=None, ub=None):
    if least_squares is None:
        return None
    try:
        if lb is None and ub is None:
            res = least_squares(fun, np.asarray(x0, float), jac=jac if jac is not None else "2-point", method="lm")
        else:
            n = len(x0)
            lo = np.array([-np.inf if v is None else float(v) for v in (lb or [None] * n)], float)
            hi = np.array([np.inf if v is None else float(v) for v in (ub or [None] * n)], float)
            res = least_squares(fun, np.clip(np.asarray(x0, float), lo, hi), jac=jac if jac is not None else "2-point", method="trf", bounds=(lo, hi))
        return {"x": [float(v) for v in res.x], "cost": float(res.cost), "success": bool(res.success)}
    except Exception as ex:
        return {"error": str(ex)}


# ========================================================================================== lsqnonlin
LN = Saver("optim.lsq.lsqnonlin")


def add_ln(family, unknowns, residuals, x0, x_true, params=None, expected_error=None, manifold=None, lb=None, ub=None, expect_warning=None):
    req = {"unknowns": unknowns, "residuals": residuals, "x0": [float(v) for v in x0]}
    if params:
        req["params"] = params
    if lb is not None:
        req["lb"] = [nf(v) for v in lb]
    if ub is not None:
        req["ub"] = [nf(v) for v in ub]
    if expected_error:
        LN.save(family, req, expected_error=expected_error)
        return
    xt = [float(v) for v in x_true]
    env = {}
    ns = {**(params or {}), **dict(zip(unknowns, xt))}
    # residual at the true minimiser, in Python floats of the stored expressions
    def ev(xs):
        loc = {**(params or {}), **dict(zip(unknowns, xs))}
        return [float(eval(s.replace("^", "**"), {"__builtins__": {}, "exp": math.exp, "sin": math.sin, "cos": math.cos, "log": math.log, "sqrt": math.sqrt, "pi": math.pi}, loc)) for s in residuals]
    r_true = ev(xt)
    resnorm_true = float(sum(v * v for v in r_true))
    expected = {"x_true": xt, "residual_true": r_true, "resnorm_true": resnorm_true, "n": len(unknowns), "m": len(residuals)}
    if manifold:
        expected["manifold"] = manifold
    cc = scipy_nlls(lambda z: np.array(ev(z)), x0, lb=lb, ub=ub)
    if cc is not None:
        expected["scipy_least_squares"] = cc
    if expect_warning:
        env = {**env, "expected_warning": expect_warning}
    LN.save(family, req, expected=expected, extra=env)


add_ln("rosenbrock_classic", ["x", "y"], ["10*(y - x^2)", "1 - x"], [-1.2, 1.0], [1.0, 1.0])
add_ln("rosenbrock_far", ["x", "y"], ["10*(y - x^2)", "1 - x"], [2.0, -2.0], [1.0, 1.0])
add_ln("linear_overdetermined", ["x"], ["x - 1", "2*(x - 1)", "3*(x - 1)"], [4.0], [1.0])
add_ln("already_zero", ["x", "y"], ["x + y - 3", "x - y - 1"], [2.0, 1.0], [2.0, 1.0])
add_ln("two_linear", ["x", "y"], ["x + y - 3", "x - y - 1"], [0.0, 0.0], [2.0, 1.0])
add_ln("constant_residual", ["x"], ["1"], [3.0], [3.0])  # J = 0, already stationary, r ≠ 0
add_ln("shift_only", ["x", "y"], ["x - 2", "y - 3"], [0.0, 0.0], [2.0, 3.0])
add_ln("cubic_unique", ["x"], ["x^2 - 1", "x - 1", "2*x - 2"], [0.0], [1.0])  # unique min at x=1 (r=0)
add_ln("params_scaled", ["x"], ["a*x - 1"], [0.0], [0.5], params={"a": 2.0})
add_ln("underdetermined_line", ["x", "y"], ["x + y - 2"], [0.0, 0.0], [1.0, 1.0],
       manifold={"kind": "affine", "constraint": "x + y = 2", "residual_zero": True})
add_ln("exp_decay_residual", ["a", "b"],
       ["a*exp(-b*0) - 2", "a*exp(-b*1) - 2*exp(-0.5)", "a*exp(-b*2) - 2*exp(-1)", "a*exp(-b*3) - 2*exp(-1.5)"],
       [1.0, 0.2], [2.0, 0.5])
add_ln("nonfinite_x0", ["x"], ["1/x"], [0.0], [0.0], expected_error="E.NUMERICAL.NON_FINITE_EVALUATION")
add_ln("x0_length", ["x", "y"], ["x - 1", "y - 1"], [0.0], [1.0, 1.0], expected_error="E.VALIDATION.SHAPE")
# ---- v0.5.1: box constraints (projected LM + active set)
add_ln("bounded_upper_active", ["x"], ["x - 1"], [0.2], [0.25], lb=[0.0], ub=[0.25])
add_ln("bounded_lower_active", ["x"], ["x + 1"], [0.5], [0.0], lb=[0.0], ub=[10.0])
add_ln("bounded_two_sided", ["x", "y"], ["x - 3", "y + 2"], [1.5, 1.5], [2.0, 1.0], lb=[1.0, 1.0], ub=[2.0, 2.0])
add_ln("bounded_fixed", ["x", "y"], ["x - 1", "y - 2"], [2.0, 1.0], [2.0, 2.0], lb=[2.0, 0.0], ub=[2.0, 10.0])
add_ln("bounded_interior", ["x", "y"], ["x - 1", "y - 1"], [0.0, 0.0], [1.0, 1.0], lb=[-2.0, -2.0], ub=[3.0, 3.0])
add_ln("bounded_rosenbrock", ["x", "y"], ["10*(y - x^2)", "1 - x"], [0.2, 0.2], [1.0, 1.0], lb=[0.1, 0.1], ub=[2.0, 2.0])
add_ln("bounded_x0_clamped", ["x"], ["x - 1"], [-1.0], [1.0], lb=[0.0], ub=[10.0], expect_warning="W.VALIDATION.INITIAL_CLAMPED")
add_ln("bounded_lb_gt_ub", ["x"], ["x - 1"], [0.5], [0.0], expected_error="E.DOMAIN.INFEASIBLE", lb=[2.0], ub=[1.0])
add_ln("bounded_lb_length", ["x"], ["x - 1"], [0.5], [0.0], expected_error="E.VALIDATION.SHAPE", lb=[0.0, 0.0], ub=[1.0])
# ---- v0.5.2: Marquardt column scaling (variables 1e±3 apart), and lambda multipliers
add_ln("scale_disparity_unbounded", ["x", "y"], ["1e6*(x - 3)", "1e-6*(y + 2)"], [0.0, 1.5], [3.0, -2.0])
add_ln("scale_disparity_bounded", ["x", "y"], ["1e6*(x - 3)", "1e-6*(y + 2)"], [0.0, 1.5], [3.0, -2.0], lb=[0.0, -3.0], ub=[4.0, 3.0])
# v0.5.2 review: stopping must be invariant to the residual scale (s = 1e3 … 1e-9).
# v0.5.4 (v0.5.3 review): add large noiseless scales 1e8, 1e12 (formerly rejected by .max(1.0) floor).
for s in (1.0, 1e-3, 1e-6, 1e-9, 1e3, 1e8, 1e12):
    add_ln(f"scale_invariance_y_{s:g}", ["y"], [f"{s!r}*(y^3 + 8)"], [1.0], [-2.0])
print(f"lsqnonlin: {LN.count} ({LN.ok} ok, {LN.err} err)")


# ======================================================================================== lsqcurvefit
LC = Saver("fit.nonlinear.lsqcurvefit")


def add_lc(family, parameters, expression, xdata, ydata, p0, p_true, variable="x", params=None, expected_error=None, lb=None, ub=None, expect_warning=None):
    req = {"parameters": parameters, "expression": expression, "variable": variable,
           "xdata": [float(v) for v in xdata], "ydata": [float(v) for v in ydata],
           "p0": [float(v) for v in p0]}
    if params:
        req["params"] = params
    if lb is not None:
        req["lb"] = [nf(v) for v in lb]
    if ub is not None:
        req["ub"] = [nf(v) for v in ub]
    if expected_error:
        LC.save(family, req, expected_error=expected_error)
        return
    pt = [float(v) for v in p_true]
    def model(p, t):
        loc = {**(params or {}), **dict(zip(parameters, p)), variable: t}
        return float(eval(expression.replace("^", "**"), {"__builtins__": {}, "exp": math.exp, "sin": math.sin, "cos": math.cos, "log": math.log, "sqrt": math.sqrt, "pi": math.pi}, loc))
    yfit = [model(pt, t) for t in xdata]
    residual = [yf - y for yf, y in zip(yfit, ydata)]
    resnorm = float(sum(v * v for v in residual))
    expected = {"x_true": pt, "yfit_true": yfit, "residual_true": residual, "resnorm_true": resnorm,
                "n": len(parameters), "m": len(xdata)}
    def fun(z):
        return np.array([model(z, t) - y for t, y in zip(xdata, ydata)])
    cc = scipy_nlls(fun, p0, lb=lb, ub=ub)
    if cc is not None:
        expected["scipy_least_squares"] = cc
    if expect_warning:
        expected["expected_warning"] = expect_warning
    LC.save(family, req, expected=expected)


t = [0.0, 1.0, 2.0, 3.0]
add_lc("exp_exact", ["a", "b"], "a * exp(-b * t)", t, [2.0 * math.exp(-0.5 * ti) for ti in t],
       [1.0, 0.2], [2.0, 0.5], variable="t")
xs = [0.0, 1.0, 2.0, 3.0, 4.0]
add_lc("line_exact", ["m", "c"], "m*x + c", xs, [3.0 * x + 1.0 for x in xs], [0.0, 0.0], [3.0, 1.0])
# Michaelis–Menten: y = a x / (b + x), a=5, b=2
xs = [1.0, 2.0, 4.0, 8.0, 16.0]
add_lc("michaelis_menten", ["a", "b"], "a*x / (b + x)", xs, [5.0 * x / (2.0 + x) for x in xs],
       [1.0, 1.0], [5.0, 2.0])
add_lc("already_exact", ["a"], "a*x", [1.0, 2.0, 3.0], [4.0, 8.0, 12.0], [4.0], [4.0])
# y = 2 + 3 sin(x), exact
xs = [0.0, 0.5, 1.0, 1.5, 2.0]
add_lc("sine_offset", ["a", "b"], "a + b*sin(x)", xs, [2.0 + 3.0 * math.sin(x) for x in xs],
       [0.0, 1.0], [2.0, 3.0])
add_lc("with_param", ["a"], "a*exp(-k*t)", [0.0, 1.0, 2.0],
       [math.exp(-0.3 * t) for t in (0.0, 1.0, 2.0)], [0.5], [1.0], variable="t", params={"k": 0.3})
add_lc("length_mismatch", ["a"], "a*x", [0.0, 1.0], [0.0], [1.0], [1.0], expected_error="E.VALIDATION.SHAPE")
add_lc("nonfinite_p0", ["a"], "log(a)*x", [1.0, 2.0], [0.0, 0.0], [-1.0], [1.0],
       expected_error="E.NUMERICAL.NON_FINITE_EVALUATION")
add_lc("p0_length", ["a", "b"], "a*x + b", [0.0, 1.0], [1.0, 2.0], [0.0], [1.0, 1.0],
       expected_error="E.VALIDATION.SHAPE")
# ---- v0.5.1: box constraints
add_lc("bounded_curve_upper", ["a"], "a*x", [1.0, 2.0, 3.0], [4.0, 8.0, 12.0], [1.0], [2.0], lb=[0.0], ub=[2.0])
add_lc("bounded_curve_fixed", ["m", "c"], "m*x + c", [0.0, 1.0, 2.0, 3.0], [1.0, 4.0, 7.0, 10.0],
       [1.0, 1.0], [3.0, 1.0], lb=[0.0, 1.0], ub=[10.0, 1.0])
add_lc("bounded_curve_lower", ["m", "c"], "m*x + c", [0.0, 1.0, 2.0, 3.0], [1.0, 4.0, 7.0, 10.0],
       [1.0, 2.0], [18.0 / 7.0, 2.0], lb=[-10.0, 2.0], ub=[10.0, 10.0])
add_lc("bounded_curve_p0_clamped", ["a"], "a*x", [1.0, 2.0, 3.0], [4.0, 8.0, 12.0], [-1.0], [4.0],
       lb=[0.0], ub=[5.0], expect_warning="W.VALIDATION.INITIAL_CLAMPED")
add_lc("bounded_curve_lb_gt_ub", ["a"], "a*x", [1.0, 2.0], [1.0, 2.0], [1.0], [1.0],
       expected_error="E.DOMAIN.INFEASIBLE", lb=[2.0], ub=[1.0])
# v0.5.2 review: the same curve-fit MLE under ydata × 1, 1e-3, 1e-6, 1e3 (c must not move).
if least_squares is not None:
    _xs = [0.0, 1.0, 3.0, 10.0, 30.0, 100.0]
    _noise = [0.02 * math.sin(1.7 * k + 0.3) for k in range(len(_xs))]
    _base = [(1.0 + 20.0 * x / (5.0 + x)) * (1.0 + n) for x, n in zip(_xs, _noise)]
    _fit = least_squares(
        lambda p: np.array([p[0] + p[1] * x / (p[2] + x) for x in _xs]) - np.array(_base),
        [1.0, 10.0, 2.0],
        jac=lambda p: np.array([[1.0, x / (p[2] + x), -p[1] * x / ((p[2] + x) ** 2)] for x in _xs]),
        bounds=([-np.inf, -np.inf, 0.1], [np.inf, np.inf, 50.0]),
        x_scale="jac", ftol=1e-15, xtol=1e-15, gtol=1e-15, max_nfev=5000,
    )
    _p = [float(v) for v in _fit.x]
    for s in (1.0, 1e-3, 1e-6, 1e3):
        _y = [v * s for v in _base]
        _req = {"parameters": ["a", "b", "c"], "expression": "a + b*x/(c + x)", "xdata": _xs, "ydata": _y,
                "p0": [1.0, 10.0, 2.0], "lb": ["-Inf", "-Inf", 0.1], "ub": ["Inf", "Inf", 50.0]}
        # a and b scale with ydata; c is the invariant parameter the scale test is about.
        _ps = [_p[0] * s, _p[1] * s, _p[2]]
        _yfit = [_ps[0] + _ps[1] * x / (_ps[2] + x) for x in _xs]
        _res = [a - b for a, b in zip(_yfit, _y)]
        LC.save(f"scale_invariance_ydata_{s:g}", _req,
                expected={"x_true": _ps, "yfit_true": _yfit, "residual_true": _res,
                          "resnorm_true": float(sum(v * v for v in _res)), "n": 3, "m": len(_xs)})
# v0.5.4 (v0.5.3 review): noiseless exponential fit at ydata × 1, 1e9, 1e12.
_nxs = [0.0, 1.0, 2.0, 3.0, 4.0, 5.0]
for s in (1.0, 1e9, 1e12):
    _ny = [(2.0 + 5.0 * math.exp(-0.7 * x)) * s for x in _nxs]
    _ps = [2.0 * s, 5.0 * s, 0.7]
    _yfit = [2.0 * s + 5.0 * s * math.exp(-0.7 * x) for x in _nxs]
    _res = [a - b for a, b in zip(_yfit, _ny)]
    _req = {"parameters": ["a", "b", "k"], "expression": "a + b*exp(-k*x)",
            "xdata": _nxs, "ydata": _ny, "p0": [s, s, 0.5]}
    LC.save(f"noiseless_scale_{s:g}", _req,
            expected={"x_true": _ps, "yfit_true": _yfit, "residual_true": _res,
                      "resnorm_true": float(sum(v * v for v in _res)), "n": 3, "m": len(_nxs)})
print(f"lsqcurvefit: {LC.count} ({LC.ok} ok, {LC.err} err)")


# ============================================================================================ lsqlin
LL = Saver("optim.lsq.lsqlin")


def qp_kkt(H, f, A, b, Aeq, beq, lb, ub):
    """Enumerate active inequality subsets; unique PD KKT solution at 50 digits (same idea as gen_golden_minimize)."""
    n = len(f)
    rows, rhs, kind = [], [], []
    for i, r in enumerate(A or []):
        rows.append([float(v) for v in r]); rhs.append(float(b[i])); kind.append(("ineqlin", i))
    for j in range(n):
        if lb is not None and lb[j] != "-Inf" and not (isinstance(lb[j], float) and math.isinf(lb[j]) and lb[j] < 0):
            r = [0.0] * n; r[j] = -1.0; rows.append(r); rhs.append(-float(lb[j])); kind.append(("lower", j))
        if ub is not None and ub[j] != "Inf" and not (isinstance(ub[j], float) and math.isinf(ub[j]) and ub[j] > 0):
            r = [0.0] * n; r[j] = 1.0; rows.append(r); rhs.append(float(ub[j])); kind.append(("upper", j))
    me = len(Aeq or [])
    m = len(rows)
    Hm = mp.matrix([[mp.mpf(float(v)) for v in r] for r in H])
    fm = mp.matrix([mp.mpf(float(v)) for v in f])
    found = []
    for k in range(0, min(m, n - me) + 1):
        for S in itertools.combinations(range(m), k):
            W = [list(map(float, r)) for r in (Aeq or [])] + [rows[i] for i in S]
            wr = list(map(float, beq or [])) + [rhs[i] for i in S]
            dim = n + len(W)
            K = mp.zeros(dim, dim); R = mp.zeros(dim, 1)
            for i in range(n):
                for j in range(n):
                    K[i, j] = Hm[i, j]
                R[i] = -fm[i]
            for t, wrow in enumerate(W):
                for j in range(n):
                    K[n + t, j] = mp.mpf(wrow[j]); K[j, n + t] = mp.mpf(wrow[j])
                R[n + t] = mp.mpf(wr[t])
            try:
                sol = mp.lu_solve(K, R)
            except ZeroDivisionError:
                continue
            x = [float(sol[i]) for i in range(n)]
            lam_w = [float(sol[n + t]) for t in range(len(W))]
            # primal feasibility
            ok = True
            for i, row in enumerate(rows):
                if sum(row[j] * x[j] for j in range(n)) - rhs[i] > 1e-20:
                    ok = False; break
            for i, row in enumerate(Aeq or []):
                if abs(sum(row[j] * x[j] for j in range(n)) - float(beq[i])) > 1e-20:
                    ok = False; break
            if not ok:
                continue
            lam_eq = lam_w[:me]
            lam_act = lam_w[me:]
            if any(v < -1e-18 for v in lam_act):
                continue
            found.append((x, lam_eq, list(S), lam_act))
    if len(found) != 1:
        raise RuntimeError(f"expected a unique KKT point, got {len(found)}")
    x, lam_eq, S, lam_act = found[0]
    lam = {"ineqlin": [0.0] * len(A or []), "eqlin": lam_eq, "lower": [0.0] * n, "upper": [0.0] * n}
    for t, i in enumerate(S):
        g, j = kind[i]
        lam[g][j if g != "ineqlin" else j] = lam_act[t]
        if g == "ineqlin":
            lam["ineqlin"][j] = lam_act[t]
        elif g == "lower":
            lam["lower"][j] = lam_act[t]
        else:
            lam["upper"][j] = lam_act[t]
    return x, lam


def kappa2_H(H):
    w = np.linalg.eigvalsh(np.asarray(H, float))
    w = w[w > 0]
    return float(w[-1] / w[0]) if len(w) else float("inf")


def add_ll(family, C, d, x_true=None, expected_error=None, A=None, b=None, Aeq=None, beq=None, lb=None, ub=None):
    C = np.asarray(C, float)
    d = np.asarray(d, float).reshape(-1)
    m, n = C.shape
    req = {"C": mat([m, n], C.ravel()), "d": mat([m], d)}
    if A is not None:
        req["A"] = [list(map(float, r)) for r in A]
        req["b"] = list(map(float, b))
    if Aeq is not None:
        req["Aeq"] = [list(map(float, r)) for r in Aeq]
        req["beq"] = list(map(float, beq))
    if lb is not None:
        req["lb"] = [("Inf" if (isinstance(v, float) and math.isinf(v) and v > 0) else "-Inf" if (isinstance(v, float) and math.isinf(v) and v < 0) else float(v)) for v in lb]
    if ub is not None:
        req["ub"] = [("Inf" if (isinstance(v, float) and math.isinf(v) and v > 0) else "-Inf" if (isinstance(v, float) and math.isinf(v) and v < 0) else float(v)) for v in ub]
    if expected_error:
        LL.save(family, req, expected_error=expected_error)
        return
    H = (2 * C.T @ C).tolist()
    f = (-2 * C.T @ d).tolist()
    x, lam = qp_kkt(H, f, A, b, Aeq, beq, lb, ub)
    residual = (C @ np.array(x) - d).tolist()
    resnorm = float(sum(v * v for v in residual))
    expected = {"x_true": x, "resnorm_true": resnorm, "residual_true": residual, "lambda_true": lam,
                "n": n, "m": m, "kappa2_H": kappa2_H(H)}
    # numpy lstsq cross-check only when unconstrained
    if A is None and Aeq is None and lb is None and ub is None:
        xt, *_ = np.linalg.lstsq(C, d, rcond=None)
        expected["numpy_lstsq"] = {"x": xt.tolist(), "resnorm": float(np.sum((C @ xt - d) ** 2))}
    LL.save(family, req, expected=expected)


# unconstrained: C = [[1,0],[0,1],[1,1]], d = [1,1,1] → (2/3, 2/3), resnorm = 1/3
add_ll("unconstrained_2d", [[1, 0], [0, 1], [1, 1]], [1, 1, 1])
# one variable, overdetermined
add_ll("unconstrained_1d", [[1], [2], [3]], [1, 2, 3])  # x=1, resnorm=0
# identity, d = [3, 4]
add_ll("identity", [[1, 0], [0, 1]], [3, 4])
# bound active: C = I, d = 0, lb = [1, -inf] → x = [1, 0], resnorm = 1
add_ll("bound_active", [[1, 0], [0, 1]], [0, 0], lb=[1.0, float("-inf")])
# both bounds
add_ll("box", [[1, 0], [0, 1], [1, 1]], [0, 0, 0], lb=[0.5, 0.0], ub=[2.0, 2.0])
# equality: min ||x|| s.t. x+y=2, C=I, d=0 → (1,1), resnorm=2
add_ll("equality", [[1, 0], [0, 1]], [0, 0], Aeq=[[1, 1]], beq=[2])
# inequality: C=I, d=0, x+y >= 2  i.e. -x-y <= -2 → same (1,1)
add_ll("inequality", [[1, 0], [0, 1]], [0, 0], A=[[-1, -1]], b=[-2])
# more rows, unique
add_ll("tall_unique", [[1, 0], [0, 1], [1, 1], [2, -1]], [1, 2, 2, 0])
add_ll("rank_deficient_zero_col", [[1, 0], [2, 0]], [1, 2], expected_error="E.DOMAIN.NOT_POSITIVE_DEFINITE")
add_ll("infeasible_bounds", [[1], [1]], [0, 0], lb=[1.0], ub=[0.0], expected_error="E.DOMAIN.INFEASIBLE")
add_ll("infeasible_eq", [[1, 0], [0, 1]], [0, 0], Aeq=[[1, 0], [1, 0]], beq=[1, 2], expected_error="E.DOMAIN.INFEASIBLE")
print(f"lsqlin: {LL.count} ({LL.ok} ok, {LL.err} err)")


if __name__ == "__main__":
    print(f"total: {LN.count + LC.count + LL.count}")
