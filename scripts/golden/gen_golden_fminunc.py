"""Golden cases for optim.local.fminunc (spec v0.4.50, 10.78): MATLAB fminunc (quasi-newton).

Truth: the local minimiser x* that the run should reach, by mpmath (40 digits) Newton on ∇f = 0 with derivatives
by mp.diff, started from scipy's BFGS answer; f*, ‖∇f(x0)‖∞ and the Hessian H* at x* (mp.diff). V-11: scipy.optimize
minimize(method="BFGS") must land within 1e-4 of x*. The tolerance a correct run must meet is derived here, not
taken from the implementation: with tol_g = optimality_tolerance·max(1, ‖∇f(x0)‖∞), ‖x − x*‖∞ ≤ 4·‖H*⁻¹‖∞·tol_g
+ 1e-9·(1 + ‖x*‖∞) when H* is positive definite; a degenerate minimum gives its own bound. NOT MATLAB output.
"""
import hashlib, json, os, platform, shutil
import numpy as np
import mpmath as mp
import scipy
from scipy.optimize import minimize

mp.mp.dps = 40
OP, VER = "optim.local.fminunc", "0.4.0"
ENV = {"engine": "mpmath 40 digits (Newton on the gradient, mp.diff); scipy BFGS as V-11 cross-check", "mpmath": mp.__version__, "numpy": np.__version__,
       "scipy": scipy.__version__, "python": platform.python_version(), "note": "NOT MATLAB output"}
DIR = f"golden/mpmath/{OP}/{VER}"
shutil.rmtree(DIR, ignore_errors=True); os.makedirs(DIR)
count = 0


def canon(o):
    return json.dumps(o, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def save(family, request, expected=None, expected_error=None, expect_warning=None, expect_pf=None):
    global count
    case = {"spec": "aeoi/0.4", "operator": OP, "operator_version": VER, "case_family": family, "request": request, "reference_env": ENV}
    if expect_pf: case["expect_postcondition_failed"] = expect_pf
    if expected is not None: case["expected"] = expected
    if expected_error is not None: case["expected_error"] = expected_error
    if expect_warning: case["expect_warning"] = expect_warning
    h = hashlib.sha256(canon(case).encode()).hexdigest()[:12]
    json.dump(case, open(f"{DIR}/{family}_{h}.json", "w"), indent=1, ensure_ascii=False)
    count += 1


def grad(f, x):
    n = len(x)
    return [mp.diff(lambda *v: f(list(v)), x, tuple(1 if k == j else 0 for k in range(n))) for j in range(n)]


def hess(f, x):
    n = len(x)
    return mp.matrix([[mp.diff(lambda *v: f(list(v)), x, tuple((k == i) + (k == j) for k in range(n))) for j in range(n)] for i in range(n)])


def case(family, names, expr, f, x0, params=None, opts=None, xstar_bound=None, warn=None, expect_pf=None, start=None):
    req = {"unknowns": names, "objective": expr, "x0": x0}
    if params: req["params"] = params
    req.update(opts or {})
    tol = (opts or {}).get("optimality_tolerance", 1e-6)
    fl = lambda v: float(f([mp.mpf(t) for t in v]))
    sp = minimize(fl, np.array(x0, float), method="BFGS", options={"gtol": 1e-10, "maxiter": 10000})
    st = start if start is not None else sp.x
    xs = list(mp.findroot(lambda *v: grad(f, list(v)), [mp.mpf(float(t)) for t in st], tol=mp.mpf(10) ** -30, maxsteps=200)) if len(names) > 1 else [mp.findroot(lambda v: grad(f, [v])[0], mp.mpf(float(st[0])), tol=mp.mpf(10) ** -30)]
    if start is None:
        assert np.max(np.abs(sp.x - np.array([float(v) for v in xs]))) <= 1e-4 * (1 + np.max(np.abs(sp.x))), (family, sp.x, xs)
    g0 = max(abs(v) for v in grad(f, [mp.mpf(t) for t in x0]))
    tolg = tol * max(1, float(g0))
    if xstar_bound is None:
        H = hess(f, xs)
        hinv = mp.inverse(H)
        hn = max(sum(abs(hinv[i, j]) for j in range(len(xs))) for i in range(len(xs)))
        bound = 4 * float(hn) * tolg + 1e-9 * (1 + max(abs(float(v)) for v in xs))
    else:
        bound = xstar_bound(tolg)
    save(family, req, expected={"x_star": [float(v) for v in xs], "f_star": float(f(xs)), "g0_inf": float(g0), "gradient_threshold": tolg, "x_tolerance": bound},
         expect_warning=warn, expect_pf=expect_pf)


ros = lambda v: 100 * (v[1] - v[0] ** 2) ** 2 + (1 - v[0]) ** 2
case("rosenbrock", ["x", "y"], "100*(y - x^2)^2 + (1 - x)^2", ros, [-1.2, 1.0])
case("rosenbrock_tight", ["x", "y"], "100*(y - x^2)^2 + (1 - x)^2", ros, [-1.2, 1.0], opts={"optimality_tolerance": 1e-12, "step_tolerance": 1e-15, "max_function_evaluations": 2000})
A = np.array([[4, 1, 0, 0, 0], [1, 3, 1, 0, 0], [0, 1, 5, 2, 0], [0, 0, 2, 6, 1], [0, 0, 0, 1, 2]], float); bq = np.array([1, -2, 3, 0, 1], float)
qexpr = " + ".join([f"{A[i,i]/2:g}*x{i}^2" for i in range(5)] + [f"{A[i,j]:g}*x{i}*x{j}" for i in range(5) for j in range(i + 1, 5) if A[i, j] != 0]) + " - (" + " + ".join(f"{bq[i]:g}*x{i}" for i in range(5)) + ")"
qf = lambda v: sum(mp.mpf(A[i, i]) / 2 * v[i] ** 2 for i in range(5)) + sum(mp.mpf(A[i, j]) * v[i] * v[j] for i in range(5) for j in range(i + 1, 5)) - sum(mp.mpf(bq[i]) * v[i] for i in range(5))
case("quadratic_5d", [f"x{i}" for i in range(5)], qexpr, qf, [0.0] * 5)
case("exp_minus_linear", ["x"], "exp(x) - 2*x", lambda v: mp.exp(v[0]) - 2 * v[0], [3.0])
case("params_scaled", ["u", "v"], "a*(u - 1)^2 + b*(v + 2)^2 + u*v", lambda v: 1e3 * (v[0] - 1) ** 2 + 0.5 * (v[1] + 2) ** 2 + v[0] * v[1], [0.0, 0.0], params={"a": 1000, "b": 0.5})
case("beale", ["x", "y"], "(1.5 - x + x*y)^2 + (2.25 - x + x*y^2)^2 + (2.625 - x + x*y^3)^2",
     lambda v: (1.5 - v[0] + v[0] * v[1]) ** 2 + (2.25 - v[0] + v[0] * v[1] ** 2) ** 2 + (2.625 - v[0] + v[0] * v[1] ** 3) ** 2, [1.0, 1.0])
case("log_barrier", ["x", "y"], "x^2 + y^2 - log(x) - log(y)", lambda v: v[0] ** 2 + v[1] ** 2 - mp.log(v[0]) - mp.log(v[1]), [2.0, 0.5])
# a degenerate minimum: x⁴ at 0 (H* = 0); |4x³| ≤ tol_g ⇒ |x| ≤ (tol_g/4)^(1/3)
case("quartic_degenerate", ["x"], "x^4", lambda v: v[0] ** 4, [1.0], xstar_bound=lambda tg: 1.01 * (tg / 4) ** (1 / 3), start=[0.0])
# a saddle: started on the x axis, every gradient has y-component 0 and BFGS walks to (0, 0)
case("saddle_on_axis", ["x", "y"], "x^2 - y^2 + y^4", lambda v: v[0] ** 2 - v[1] ** 2 + v[1] ** 4, [1.0, 0.0], warn="W.DOMAIN.SADDLE_POINT", expect_pf=["not_saddle"],
     start=[0.0, 0.0], xstar_bound=lambda tg: 2 * tg + 1e-9)
# errors
save("err_log_negative_start", {"unknowns": ["x"], "objective": "log(x) + x^2", "x0": [-1.0]}, expected_error="E.NUMERICAL.NON_FINITE_EVALUATION")
save("err_iteration_limit", {"unknowns": ["x", "y"], "objective": "100*(y - x^2)^2 + (1 - x)^2", "x0": [-1.2, 1.0], "max_iterations": 3}, expected_error="E.NUMERICAL.NO_CONVERGENCE")
save("err_unbounded", {"unknowns": ["x"], "objective": "-x", "x0": [0.0]}, expected_error="E.DOMAIN.UNBOUNDED")
save("err_unknown_name", {"unknowns": ["x"], "objective": "x^2 + z", "x0": [1.0]}, expected_error="E.VALIDATION.EXPRESSION")
save("err_x0_length", {"unknowns": ["x", "y"], "objective": "x^2 + y^2", "x0": [1.0]}, expected_error="E.VALIDATION.SHAPE")
print(f"{OP}: {count} cases")
