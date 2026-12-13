"""Golden cases for stats.test.ttest (spec v0.4.51, 10.80): MATLAB ttest (one-sample, paired) and ttest2.

Truth: means, variances, t, the Welch dof, p (mpmath.betainc) and the interval (t quantile by mp.findroot) at 40
digits from the f64 data. V-11: scipy.stats ttest_1samp / ttest_rel / ttest_ind (equal_var, alternative) must give
the same t and p to 1e-10 relative. NOT MATLAB output.
"""
import hashlib, json, os, platform, shutil
import numpy as np
import mpmath as mp
import scipy
from scipy import stats as st

mp.mp.dps = 40
SEED = 20261213
rng = np.random.default_rng(SEED)
OP, VER = "stats.test.ttest", "0.4.0"
ENV = {"engine": "mpmath 40 digits (moments, betainc, findroot); scipy.stats ttest_* as V-11 cross-check", "mpmath": mp.__version__,
       "numpy": np.__version__, "scipy": scipy.__version__, "python": platform.python_version(), "seed": SEED, "note": "NOT MATLAB output"}
DIR = f"golden/mpmath/{OP}/{VER}"
shutil.rmtree(DIR, ignore_errors=True); os.makedirs(DIR)
count = 0
M = mp.mpf


def canon(o):
    return json.dumps(o, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def save(family, request, expected=None, expected_error=None, expect_warning=None):
    global count
    case = {"spec": "aeoi/0.4", "operator": OP, "operator_version": VER, "case_family": family, "request": request, "reference_env": ENV}
    if expected is not None: case["expected"] = expected
    if expected_error is not None: case["expected_error"] = expected_error
    if expect_warning: case["expect_warning"] = expect_warning
    h = hashlib.sha256(canon(case).encode()).hexdigest()[:12]
    json.dump(case, open(f"{DIR}/{family}_{h}.json", "w"), indent=1, ensure_ascii=False)
    count += 1


def f(v):
    v = float(v)
    return v if np.isfinite(v) else ("NaN" if np.isnan(v) else ("Inf" if v > 0 else "-Inf"))


def enc(x):
    return {"dtype": "f64", "shape": [len(x)], "data": [f(v) for v in x]}


def tail_upper(t, nu):
    if t == 0: return M(1) / 2
    half = mp.betainc(nu / 2, M(1) / 2, 0, nu / (nu + t * t), regularized=True) / 2
    return half if t > 0 else 1 - half


def tq(q, nu):
    """t with P(T > t) = q."""
    if q == M(1) / 2: return M(0)
    g = lambda z: mp.log(tail_upper(z, nu)) - mp.log(q)
    return mp.findroot(g, M(float(st.t.isf(float(q), float(nu)))), tol=M(10) ** -50)


def stats_of(v):
    v = [M(float(t)) for t in v]
    n = len(v); m = mp.fsum(v) / n
    var = mp.fsum((t - m) ** 2 for t in v) / (n - 1) if n > 1 else M(0)
    return n, m, var


def case(family, x, y=None, test=None, m=None, alpha=None, tail=None, vartype=None, warn=None):
    x = np.asarray(x, float); req = {"x": enc(x)}
    if y is not None: y = np.asarray(y, float); req["y"] = enc(y)
    for k, v in (("test", test), ("m", m), ("alpha", alpha), ("tail", tail), ("vartype", vartype)):
        if v is not None: req[k] = v
    kind = test or ("paired" if y is not None else "one_sample")
    a = M(alpha if alpha is not None else 0.05); tl = tail or "both"; m0 = M(m or 0)
    if kind == "two_sample":
        xs, ys = x[~np.isnan(x)], y[~np.isnan(y)]
        nx, mx, vx = stats_of(xs); ny, my, vy = stats_of(ys)
        est = mx - my
        if vartype == "unequal":
            se2 = vx / nx + vy / ny; se = mp.sqrt(se2); df = se2 ** 2 / ((vx / nx) ** 2 / (nx - 1) + (vy / ny) ** 2 / (ny - 1))
            sd = [f(mp.sqrt(vx)), f(mp.sqrt(vy))]
        else:
            df = M(nx + ny - 2); sp = mp.sqrt(((nx - 1) * vx + (ny - 1) * vy) / df); se = sp * mp.sqrt(M(1) / nx + M(1) / ny); sd = f(sp)
        null = M(0); ns = [int(nx), int(ny)]
        sref = st.ttest_ind(xs, ys, equal_var=(vartype != "unequal"), alternative={"both": "two-sided", "right": "greater", "left": "less"}[tl])
    else:
        if kind == "paired":
            keep = ~np.isnan(x) & ~np.isnan(y); d = x[keep] - y[keep]
        else:
            d = x[~np.isnan(x)]
        n, mu, var = stats_of(d) if kind == "one_sample" else stats_of(d)
        if kind == "paired":
            # the differences are formed in f64 by the operator; the truth uses the exact differences of the f64 data
            dd = [M(float(a_)) - M(float(b_)) for a_, b_ in zip(x[keep], y[keep])]
            n = len(dd); mu = mp.fsum(dd) / n; var = mp.fsum((t - mu) ** 2 for t in dd) / (n - 1)
        est = mu; se = mp.sqrt(var / n); df = M(n - 1); sd = f(mp.sqrt(var)); null = m0; ns = [int(n)]
        sref = st.ttest_1samp(d, float(m0), alternative={"both": "two-sided", "right": "greater", "left": "less"}[tl])
    t = (est - null) / se if se != 0 else (mp.inf if est > null else (mp.ninf if est < null else mp.nan))
    if mp.isnan(t):
        p = mp.nan
    elif tl == "both":
        p = 2 * tail_upper(abs(t), df) if mp.isfinite(t) else M(0)
    elif tl == "right":
        p = tail_upper(t, df) if mp.isfinite(t) else (M(0) if t > 0 else M(1))
    else:
        p = 1 - tail_upper(t, df) if mp.isfinite(t) else (M(0) if t < 0 else M(1))
    if tl == "both":
        c = tq(a / 2, df); ci = [est - c * se, est + c * se]
    elif tl == "right":
        ci = [est - tq(a, df) * se, mp.inf]
    else:
        ci = [mp.ninf, est + tq(a, df) * se]
    if se != 0:
        assert abs(sref.statistic - float(t)) <= 1e-10 * abs(float(t)) + 1e-14, (family, sref.statistic, t)
        assert abs(sref.pvalue - float(p)) <= 1e-9 * float(p) + 1e-300, (family, sref.pvalue, p)
    exp = {"p": f(p), "tstat": f(t), "df": f(df), "ci": [f(c) for c in ci], "estimate": f(est), "sd": sd, "n": ns, "test": kind,
           "h": None if mp.isnan(p) else bool(p <= a)}
    save(family, req, expected=exp, expect_warning=warn)


x = rng.normal(10.3, 2, 25)
case("one_sample_both", x, m=10)
case("one_sample_right", x, m=9.5, tail="right")
case("one_sample_left", x, m=9.5, tail="left")
case("one_sample_alpha", x, m=10, alpha=0.01)
case("one_sample_default_m", rng.normal(0.2, 1, 40))
case("one_sample_tiny_p", rng.normal(50, 1, 60), m=40)
xn = x.copy(); xn[[3, 9]] = np.nan; case("one_sample_nan", xn, m=10)
y = x + rng.normal(0.4, 0.5, 25)
case("paired", x, y)
case("paired_m", x, y, m=-0.5, tail="left")
yn = y.copy(); yn[[0, 5]] = np.nan; case("paired_nan_pairs", xn, yn)
a = rng.normal(5, 1, 18); b = rng.normal(5.8, 1, 23); c = rng.normal(5.5, 3, 12)
case("two_sample_equal", a, b, test="two_sample")
case("two_sample_welch", a, c, test="two_sample", vartype="unequal")
case("two_sample_welch_right", c, a, test="two_sample", vartype="unequal", tail="right")
case("two_sample_one_obs", a, [7.0], test="two_sample")
case("two_sample_large", rng.normal(0, 1, 5000), rng.normal(0.03, 1, 4000), test="two_sample")
case("zero_variance", [3.0, 3.0, 3.0, 3.0], m=2, warn="W.DOMAIN.ZERO_VARIANCE")
# errors
save("err_one_sample_with_y", {"x": enc(x), "y": enc(y), "test": "one_sample"}, expected_error="E.VALIDATION.OPTION_CONFLICT")
save("err_two_sample_m", {"x": enc(a), "y": enc(b), "test": "two_sample", "m": 1.0}, expected_error="E.VALIDATION.OPTION_CONFLICT")
save("err_vartype_paired", {"x": enc(x), "y": enc(y), "vartype": "unequal"}, expected_error="E.VALIDATION.OPTION_CONFLICT")
save("err_paired_lengths", {"x": enc(a), "y": enc(b)}, expected_error="E.VALIDATION.SHAPE")
save("err_one_obs", {"x": enc([1.0])}, expected_error="E.VALIDATION.SHAPE")
save("err_inf", {"x": enc([1.0, np.inf, 2.0])}, expected_error="E.VALIDATION.NON_FINITE")
save("err_two_sample_no_y", {"x": enc(a), "test": "two_sample"}, expected_error="E.VALIDATION.SCHEMA")
print(f"{OP}: {count} cases")
