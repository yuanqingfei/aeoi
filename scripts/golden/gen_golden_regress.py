"""Golden cases for stats.regression.regress (spec v0.4.50, 10.77): MATLAB [b, bint, r, rint, stats] = regress(y, X, alpha).

Truth: the least-squares problem solved in mpmath at 50 digits (normal equations, LU in mpmath), and every statistic
(standard errors, t / F, R², the leave-one-out residual intervals of MATLAB regress) computed from it in mpmath; the
t and F probabilities with mpmath's regularized incomplete beta (betainc). V-11 cross-check: numpy.linalg.lstsq for b
and scipy.stats (t.ppf, t.sf, f.sf) for the probabilities. NOT MATLAB output.
"""
import hashlib, json, os, platform, shutil
import numpy as np
import mpmath as mp
import scipy
from scipy import stats as st

mp.mp.dps = 50
SEED = 20261212
rng = np.random.default_rng(SEED)
OP, VER = "stats.regression.regress", "0.4.0"
ENV = {"engine": "mpmath (50 digits) for b and every statistic; numpy lstsq and scipy.stats as V-11 cross-checks", "mpmath": mp.__version__,
       "numpy": np.__version__, "scipy": scipy.__version__, "python": platform.python_version(), "seed": SEED, "note": "NOT MATLAB output"}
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


def enc(x):
    x = np.asarray(x, float)
    return {"dtype": "f64", "shape": list(x.shape), "data": [f(v) for v in x.ravel()]}


def f(v):
    v = float(v)
    return v if np.isfinite(v) else ("NaN" if np.isnan(v) else ("Inf" if v > 0 else "-Inf"))


def tinv_upper(q, nu):
    """t such that P(T > t) = q, nu dof, by bisection/Newton on mpmath's exact tail (50 digits)."""
    tail = lambda t: mp.betainc(mp.mpf(nu) / 2, mp.mpf(1) / 2, 0, nu / (nu + t * t), regularized=True) / 2
    lo, hi = mp.mpf(0), mp.mpf(1)
    while tail(hi) > q: hi *= 2
    for _ in range(200):
        mid = (lo + hi) / 2
        if tail(mid) > q: lo = mid
        else: hi = mid
    return (lo + hi) / 2


def truth(X, y, alpha):
    n, p = X.shape
    keep = [i for i in range(n) if np.isfinite(y[i]) and np.all(np.isfinite(X[i]))]
    Xm = mp.matrix([[mp.mpf(float(v)) for v in X[i]] for i in keep]); ym = mp.matrix([mp.mpf(float(y[i])) for i in keep])
    m = len(keep)
    XtX = Xm.T * Xm; XtXi = mp.inverse(XtX)
    b = XtXi * (Xm.T * ym)
    yhat = Xm * b; r = ym - yhat
    nu = m - p
    sse = sum(v * v for v in r); s2 = sse / nu
    se = [mp.sqrt(XtXi[j, j] * s2) for j in range(p)]
    a = mp.mpf(alpha)
    tval = tinv_upper(a / 2, nu)
    tstat = [b[j] / se[j] for j in range(p)]
    pval = [mp.betainc(mp.mpf(nu) / 2, mp.mpf(1) / 2, 0, nu / (nu + t * t), regularized=True) for t in tstat]
    # hat diagonal and MATLAB regress's leave-one-out residual intervals
    H = Xm * XtXi * Xm.T
    h = [H[i, i] for i in range(m)]
    if nu > 1:
        tr = tinv_upper(a / 2, nu - 1)
        ser = [mp.sqrt(1 - h[i]) * mp.sqrt(max(mp.mpf(0), nu * s2 / (nu - 1) - r[i] ** 2 / ((nu - 1) * (1 - h[i])))) for i in range(m)]
    else:
        tr = tval
        ser = [mp.sqrt(1 - h[i]) * mp.sqrt(s2) for i in range(m)]
    ybar = sum(ym) / m
    tss = sum((v - ybar) ** 2 for v in ym); rss = sum((v - ybar) ** 2 for v in yhat)
    r2 = 1 - sse / tss
    F = (rss / (p - 1)) / s2 if p > 1 else mp.nan
    pF = mp.betainc(mp.mpf(nu) / 2, mp.mpf(p - 1) / 2, 0, nu / (nu + (p - 1) * F), regularized=True) if p > 1 else mp.nan
    R = [mp.nan] * n; RI = [[mp.nan, mp.nan] for _ in range(n)]
    for k, i in enumerate(keep):
        R[i] = r[k]; RI[i] = [r[k] - tr * ser[k], r[k] + tr * ser[k]]
    # V-11 cross-checks (independent engines)
    bl = np.linalg.lstsq(X[keep], y[keep], rcond=None)[0]
    assert np.allclose(bl, [float(v) for v in b], rtol=1e-8, atol=1e-10 * max(1, np.max(np.abs(bl)))), "lstsq"
    assert abs(st.t.ppf(1 - alpha / 2, nu) - float(tval)) <= 1e-10 * float(tval), "t.ppf"
    if p > 1 and np.isfinite(float(F)):
        sv = st.f.sf(float(F), p - 1, nu)
        assert abs(sv - float(pF)) <= 1e-9 * max(float(pF), 1e-300) + 1e-300, ("f.sf", sv, float(pF))
    return {"b": [f(v) for v in b], "bint": [f(v) for j in range(p) for v in (b[j] - tval * se[j], b[j] + tval * se[j])],
            "std_errors": [f(v) for v in se], "t": [f(v) for v in tstat], "p_values": [f(v) for v in pval],
            "r": [f(v) for v in R], "rint": [f(v) for row in RI for v in row],
            "r_squared": f(r2), "f_statistic": f(F), "f_p_value": f(pF), "error_variance": f(s2),
            "dof": nu, "rows_used": m, "t_critical": f(tval)}


def case(family, X, y, alpha=None, warn=None):
    X = np.asarray(X, float); y = np.asarray(y, float)
    req = {"y": enc(y), "X": enc(X)}
    if alpha is not None: req["alpha"] = alpha
    exp = truth(X, y, 0.05 if alpha is None else alpha)
    # RG-6 predicted independently: with the exact residual norm, is ‖r‖ above 1e4·sqrt(m)·u·‖y‖∞ (κ ≥ 1)?
    keep = [i for i in range(len(y)) if np.isfinite(y[i]) and np.all(np.isfinite(X[i]))]
    rn = float(np.sqrt(sum(float(v) ** 2 for v in exp["r"] if v != "NaN")))
    level = np.sqrt(len(keep)) * 2.0 ** -53 * float(np.max(np.abs(y[keep])))
    pf = ["statistics_resolved"] if rn <= 1e4 * level else None
    save(family, req, expected=exp, expect_warning=warn, expect_pf=pf)


n = 30
x1 = rng.uniform(0, 10, n); x2 = rng.uniform(-5, 5, n)
X = np.column_stack([np.ones(n), x1, x2]); y = 1.5 + 0.8 * x1 - 0.3 * x2 + rng.normal(0, 0.5, n)
case("intercept_two_predictors", X, y)
case("alpha_0_01", X, y, alpha=0.01)
Xq = np.column_stack([np.ones(n), x1, x1 ** 2]); case("quadratic_trend", Xq, 2 - x1 + 0.1 * x1 ** 2 + rng.normal(0, 1, n))
# a constant column that is not the first one, and an implied constant (dummy coding)
case("constant_last", X[:, [1, 2, 0]], y)
g = (np.arange(n) % 2).astype(float); case("implied_constant_dummies", np.column_stack([g, 1 - g, x1]), 3 * g + 1 + 0.5 * x1 + rng.normal(0, 0.2, n))
# no constant: R² and F are reported but warned about (W.DOMAIN.NO_CONSTANT)
case("no_constant", np.column_stack([x1, x2]), 0.8 * x1 - 0.3 * x2 + rng.normal(0, 0.5, n), warn="W.DOMAIN.NO_CONSTANT")
# small samples: nu = 1 and nu = 2 (rint's special cases)
case("dof_one", X[:4], y[:4])
case("dof_two", X[:5], y[:5])
# a single predictor column of ones: mean and its interval; F undefined (p = 1)
case("mean_only", np.ones((12, 1)), rng.normal(5, 2, 12))
# missing values are skipped (MATLAB regress); their residuals are NaN
ym = y.copy(); ym[[3, 17]] = np.nan; Xm = X.copy(); Xm[8, 2] = np.nan
case("missing_values", Xm, ym)
# large offset and scale: column scaling keeps the fit accurate
Xs = np.column_stack([np.ones(n), 1e6 + x1, 1e-3 * x2]); case("badly_scaled", Xs, 4 + 2e-6 * (1e6 + x1) + rng.normal(0, 0.1, n), warn=None)
# an outlier: its residual interval excludes 0
yo = y.copy(); yo[11] += 6.0; case("outlier", X, yo)
# exact fit up to rounding
case("exact_fit", X, 1.0 + 2.0 * x1 - 3.0 * x2)
# errors
save("err_rank_deficient", {"y": enc(y), "X": enc(np.column_stack([np.ones(n), x1, 2 * x1]))}, expected_error="E.VALIDATION.RANK_DEFICIENT")
save("err_rows_mismatch", {"y": enc(y[:-1]), "X": enc(X)}, expected_error="E.VALIDATION.SHAPE")
save("err_no_dof", {"y": enc(y[:3]), "X": enc(X[:3])}, expected_error="E.VALIDATION.SHAPE")
save("err_alpha", {"y": enc(y), "X": enc(X), "alpha": 1.5}, expected_error="E.VALIDATION.SCHEMA")
save("err_inf", {"y": enc(np.where(np.arange(n) == 2, np.inf, y)), "X": enc(X)}, expected_error="E.VALIDATION.NON_FINITE")
print(f"{OP}: {count} cases")
