#!/usr/bin/env python3
"""Golden cases for calculus.quadrature.integral2 (spec v0.4.47, 10.74).

Truth: analytic values where they exist, each cross-checked (rule 6) against an independent nested mpmath
quadrature at 30 digits; nested mpmath alone otherwise. scipy.integrate.dblquad is a V-11 cross-check only.
The integrand is given twice: as the 3.15 expression sent to the operator and as a Python/mpmath function
written by hand for the truth. NOT MATLAB output. Golden store: golden/mpmath/<op>/0.4.0 (V-3).
"""
import hashlib, json, math, os, platform, shutil
import numpy as np
import mpmath as mp
import scipy
from scipy.integrate import dblquad

mp.mp.dps = 30
os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
OP, VER = "calculus.quadrature.integral2", "0.4.0"
D = f"golden/mpmath/{OP}/{VER}"
shutil.rmtree(D, ignore_errors=True)
os.makedirs(D)
ENV = {"engine": "mpmath", "mpmath": mp.__version__, "dps": 30, "scipy": scipy.__version__, "numpy": np.__version__, "python": platform.python_version(),
       "method": "analytic (cross-checked by nested mpmath.quad) or nested mpmath.quad at 30 digits; scipy dblquad is a V-11 cross-check only",
       "note": "high-precision truth; NOT MATLAB output"}
n_ok = n_err = 0


def canon(o):
    return json.dumps(o, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def save(family, req, expected=None, expected_error=None):
    global n_ok, n_err
    case = {"spec": "aeoi/0.4", "operator": OP, "operator_version": VER, "case_family": family, "request": req, "reference_env": ENV}
    if expected is not None:
        case["expected"] = expected
        n_ok += 1
    if expected_error is not None:
        case["expected_error"] = expected_error
        n_err += 1
    h = hashlib.sha256(canon(case).encode()).hexdigest()[:12]
    json.dump(case, open(f"{D}/{family}_{h}.json", "w"), indent=1, ensure_ascii=False, allow_nan=False)


def lim(v):
    return {"Inf": mp.inf, "-Inf": -mp.inf}.get(v, v)


def case(family, expr, xl, yl, f, ya=None, yb=None, exact=None, params=None, rel_tol=None, abs_tol=None, variables=None):
    """f(x, y) in mpmath; ya / yb: callables for expression limits (else constants from yl)."""
    req = {"expression": expr, "x_limits": xl, "y_limits": yl}
    for k, v in (("params", params), ("rel_tol", rel_tol), ("abs_tol", abs_tol), ("variables", variables)):
        if v is not None:
            req[k] = v
    lo = ya or (lambda x, c=yl[0]: lim(c))
    hi = yb or (lambda x, c=yl[1]: lim(c))
    xa, xb = lim(xl[0]), lim(xl[1])
    sign = 1
    if xa > xb:
        xa, xb, sign = xb, xa, -1
    nested = sign * mp.quad(lambda x: mp.quad(lambda y: f(x, y), [lo(x), hi(x)]), [xa, xb])
    if exact is not None:
        assert abs(nested - exact) <= mp.mpf("1e-20") * max(1, abs(exact)), (family, nested, exact)
        truth = exact
    else:
        truth = nested
    # V-11: scipy dblquad (func(y, x)); finite-limit cases only, loose agreement
    if all(isinstance(v, (int, float)) for v in xl) and sign > 0:
        sv, _ = dblquad(lambda y, x: float(f(x, y)), float(xa), float(xb), lambda x: float(lo(x)), lambda x: float(hi(x)), epsabs=1e-12, epsrel=1e-10)
        assert abs(sv - float(truth)) <= 1e-7 * max(1.0, abs(float(truth))), (family, sv, truth)
    save(family, req, expected={"value_true": float(truth), "truth_kind": "analytic" if exact is not None else "nested mpmath.quad 30 digits",
                                "rel_tol": rel_tol if rel_tol is not None else 1e-6, "abs_tol": abs_tol if abs_tol is not None else 1e-10})


case("rectangle_xy", "x*y", [0, 1], [0, 2], lambda x, y: x * y, exact=mp.mpf(1))
case("triangle_area", "1", [0, 1], [0, "x"], lambda x, y: 1, yb=lambda x: x, exact=mp.mpf(1) / 2)
case("unit_disk_area", "1", [-1, 1], ["-sqrt(1 - x^2)", "sqrt(1 - x^2)"], lambda x, y: 1,
     ya=lambda x: -mp.sqrt(1 - x * x), yb=lambda x: mp.sqrt(1 - x * x), exact=mp.pi)
case("gaussian_plane", "exp(-x^2 - y^2)", ["-Inf", "Inf"], ["-Inf", "Inf"], lambda x, y: mp.exp(-x * x - y * y), exact=mp.pi)
case("exp_quadrant", "exp(-x - y)", [0, "Inf"], [0, "Inf"], lambda x, y: mp.exp(-x - y), exact=mp.mpf(1))
case("corner_singularity", "1/sqrt(x + y)", [0, 1], [0, 1], lambda x, y: 1 / mp.sqrt(x + y), exact=mp.mpf(4) / 3 * (2 * mp.sqrt(2) - 2))
case("polynomial_params_variable_limit", "a*x^2 + b*y", [0, 2], [-1, "x"], lambda x, y: 3 * x * x + 0.5 * y, yb=lambda x: x,
     params={"a": 3, "b": 0.5}, exact=mp.mpf(3) * (mp.mpf(16) / 4 + mp.mpf(8) / 3) + mp.mpf("0.5") * (mp.mpf(8) / 6 - 1))
case("reversed_x", "x*y", [1, 0], [0, 2], lambda x, y: x * y, exact=mp.mpf(-1))
case("oscillatory", "cos(10*x*y)", [0, 1], [0, 1], lambda x, y: mp.cos(10 * x * y))
case("tight_tolerance", "x^2*y^2 + sin(x + y)", [0, 1], [0, 1], lambda x, y: x ** 2 * y ** 2 + mp.sin(x + y), rel_tol=1e-11, abs_tol=1e-13)
case("named_variables", "r*exp(-r^2)", [0, 2], [0, "2*pi"], lambda x, y: x * mp.exp(-x * x), yb=lambda x: 2 * mp.pi, variables=["r", "theta"],
     exact=mp.pi * (1 - mp.exp(-4)))
# errors
save("y_limit_uses_y", {"expression": "1", "x_limits": [0, 1], "y_limits": [0, "y"]}, expected_error="E.VALIDATION.EXPRESSION")
save("bad_expression", {"expression": "x*", "x_limits": [0, 1], "y_limits": [0, 1]}, expected_error="E.VALIDATION.EXPRESSION")
save("same_infinite_x", {"expression": "1", "x_limits": ["Inf", "Inf"], "y_limits": [0, 1]}, expected_error="E.VALIDATION.RANGE")
save("same_variables", {"expression": "x", "x_limits": [0, 1], "y_limits": [0, 1], "variables": ["x", "x"]}, expected_error="E.VALIDATION.EXPRESSION")
save("log_negative", {"expression": "log(x)*y", "x_limits": [-1, 1], "y_limits": [0, 1]}, expected_error="E.NUMERICAL.NON_FINITE_EVALUATION")
save("divergent", {"expression": "1/(1 + x)", "x_limits": [0, "Inf"], "y_limits": [0, 1]}, expected_error="E.NUMERICAL.NO_CONVERGENCE")
print(f"integral2: {n_ok + n_err} ({n_ok} ok, {n_err} err)")
