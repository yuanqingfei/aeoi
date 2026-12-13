"""Golden cases for stats.distribution.eval (spec v0.4.51, 10.79).

Truth: mpmath at 40 digits — ncdf / npdf, betainc and gammainc (regularized), exact sums for discrete point masses,
and quantiles by mp.findroot on the 40-digit cumulative function (the smallest integer for discrete laws). V-11:
scipy.stats (cdf / sf / pdf / ppf / isf) must agree to 1e-9 relative where its value is not denormal. NOT MATLAB.
"""
import hashlib, json, os, platform, shutil
import numpy as np
import mpmath as mp
import scipy
from scipy import stats as st

mp.mp.dps = 40
OP, VER = "stats.distribution.eval", "0.4.0"
ENV = {"engine": "mpmath 40 digits (betainc, gammainc, ncdf, exact sums; findroot for quantiles); scipy.stats as V-11 cross-check",
       "mpmath": mp.__version__, "numpy": np.__version__, "scipy": scipy.__version__, "python": platform.python_version(), "note": "NOT MATLAB output"}
DIR = f"golden/mpmath/{OP}/{VER}"
shutil.rmtree(DIR, ignore_errors=True); os.makedirs(DIR)
count = 0


def canon(o):
    return json.dumps(o, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def save(family, request, expected=None, expected_error=None):
    global count
    case = {"spec": "aeoi/0.4", "operator": OP, "operator_version": VER, "case_family": family, "request": request, "reference_env": ENV}
    if expected is not None: case["expected"] = expected
    if expected_error is not None: case["expected_error"] = expected_error
    h = hashlib.sha256(canon(case).encode()).hexdigest()[:12]
    json.dump(case, open(f"{DIR}/{family}_{h}.json", "w"), indent=1, ensure_ascii=False)
    count += 1


def f(v):
    v = float(v)
    return v if np.isfinite(v) else ("NaN" if np.isnan(v) else ("Inf" if v > 0 else "-Inf"))


def enc(x):
    x = np.asarray(x, float)
    return {"dtype": "f64", "shape": list(x.shape), "data": [f(v) for v in x.ravel()]}


M = mp.mpf
R = lambda **k: k
# 40-digit (lower, upper, pdf) for each law; x is an mpf
def law(name, p):
    if name == "normal":
        mu, s = M(p.get("mu", 0)), M(p.get("sigma", 1))
        return (lambda x: mp.ncdf((x - mu) / s), lambda x: mp.ncdf(-(x - mu) / s), lambda x: mp.npdf(x, mu, s), (mp.ninf, mp.inf), False)
    if name == "t":
        nu = M(p["nu"])
        def lo(x):
            if x == 0: return M(1) / 2
            half = mp.betainc(nu / 2, M(1) / 2, 0, nu / (nu + x * x), regularized=True) / 2
            return 1 - half if x > 0 else half
        return (lo, lambda x: lo(-x), lambda x: mp.gamma((nu + 1) / 2) / (mp.sqrt(nu * mp.pi) * mp.gamma(nu / 2)) * (1 + x * x / nu) ** (-(nu + 1) / 2), (mp.ninf, mp.inf), False)
    if name in ("chi2", "gamma", "exponential"):
        a, b = {"chi2": (M(p.get("nu", 1)) / 2, M(2)), "gamma": (M(p.get("a", 1)), M(p.get("b", 1))), "exponential": (M(1), M(p.get("mu", 1)))}[name]
        return (lambda x: mp.gammainc(a, 0, x / b, regularized=True) if x > 0 else M(0), lambda x: mp.gammainc(a, x / b, mp.inf, regularized=True) if x > 0 else M(1),
                lambda x: (x / b) ** (a - 1) * mp.exp(-x / b) / (b * mp.gamma(a)) if x > 0 else (M(0) if a > 1 else (1 / b if a == 1 else mp.inf)), (0, mp.inf), False)
    if name == "f":
        d1, d2 = M(p["nu1"]), M(p["nu2"])
        lo = lambda x: mp.betainc(d1 / 2, d2 / 2, 0, d1 * x / (d1 * x + d2), regularized=True) if x > 0 else M(0)
        up = lambda x: mp.betainc(d2 / 2, d1 / 2, 0, d2 / (d1 * x + d2), regularized=True) if x > 0 else M(1)
        pdf = lambda x: mp.sqrt((d1 * x) ** d1 * d2 ** d2 / (d1 * x + d2) ** (d1 + d2)) / (x * mp.beta(d1 / 2, d2 / 2)) if x > 0 else M(0)
        return (lo, up, pdf, (0, mp.inf), False)
    if name == "beta":
        a, b = M(p["a"]), M(p["b"])
        return (lambda x: mp.betainc(a, b, 0, x, regularized=True), lambda x: mp.betainc(a, b, x, 1, regularized=True),
                lambda x: x ** (a - 1) * (1 - x) ** (b - 1) / mp.beta(a, b), (0, 1), False)
    if name == "binomial":
        n, q = int(p["n"]), M(p["p"])
        pmf = lambda k: mp.binomial(n, k) * q ** k * (1 - q) ** (n - k) if 0 <= k <= n and k == int(k) else M(0)
        lo = lambda x: M(0) if x < 0 else (M(1) if x >= n else mp.fsum(pmf(k) for k in range(int(mp.floor(x)) + 1)))
        up = lambda x: M(1) if x < 0 else (M(0) if x >= n else mp.fsum(pmf(k) for k in range(int(mp.floor(x)) + 1, n + 1)))
        return (lo, up, pmf, (0, n), True)
    lam = M(p["lambda"])
    pmf = lambda k: mp.exp(-lam) * lam ** k / mp.factorial(k) if k >= 0 and k == int(k) else M(0)
    lo = lambda x: M(0) if x < 0 else mp.gammainc(mp.floor(x) + 1, lam, mp.inf, regularized=True)
    up = lambda x: M(1) if x < 0 else mp.gammainc(mp.floor(x) + 1, 0, lam, regularized=True)
    return (lo, up, pmf, (0, mp.inf), True)


SCIPY = {"normal": lambda p: st.norm(p.get("mu", 0), p.get("sigma", 1)), "t": lambda p: st.t(p["nu"]), "chi2": lambda p: st.chi2(p["nu"]),
         "f": lambda p: st.f(p["nu1"], p["nu2"]), "exponential": lambda p: st.expon(scale=p.get("mu", 1)), "gamma": lambda p: st.gamma(p["a"], scale=p.get("b", 1)),
         "beta": lambda p: st.beta(p["a"], p["b"]), "binomial": lambda p: st.binom(int(p["n"]), p["p"]), "poisson": lambda p: st.poisson(p["lambda"])}


def quantile(lo, up, supp, disc, q, upper):
    if disc:
        ok = (lambda k: up(k) <= q) if upper else (lambda k: lo(k) >= q)
        k = 0
        while not ok(k): k += 1
        return M(k)
    if (q == 0 and not upper) or (q == 1 and upper): return supp[0]
    if (q == 1 and not upper) or (q == 0 and upper): return supp[1]
    return None


def case(family, name, params, func, vals, tail=None, shape=None):
    lo, up, pdf, supp, disc = law(name, params)
    sp = SCIPY[name](params)
    req = {"distribution": name, "function": func}
    if params: req["parameters"] = params
    if tail: req["tail"] = tail
    v = np.asarray(vals, float)
    req["p" if func == "inv" else "x"] = enc(v.reshape(shape)) if shape else (f(float(v)) if np.ndim(vals) == 0 else enc(v))
    out = []
    for t in v.ravel():
        if np.isnan(t):
            out.append(mp.nan); continue
        x = M(float(t)) if np.isfinite(t) else (mp.inf if t > 0 else mp.ninf)
        if func == "pdf":
            r = pdf(x) if supp[0] <= x <= supp[1] and np.isfinite(t) else M(0)
            ref = sp.pmf(t) if disc else sp.pdf(t)
        elif func == "cdf":
            r = up(x) if tail == "upper" else lo(x)
            ref = sp.sf(t) if tail == "upper" else sp.cdf(t)
        else:
            q = x; r = quantile(lo, up, supp, disc, q, tail == "upper")
            if r is None:
                # solve on the log scale of the side whose probability is ≤ 1/2 (1 − q is exact in mpmath)
                if tail == "upper":
                    g = (lambda z: mp.log(up(z)) - mp.log(q)) if q <= 0.5 else (lambda z: mp.log(lo(z)) - mp.log(1 - q))
                else:
                    g = (lambda z: mp.log(lo(z)) - mp.log(q)) if q <= 0.5 else (lambda z: mp.log(up(z)) - mp.log(1 - q))
                x0 = sp.isf(float(q)) if tail == "upper" else sp.ppf(float(q))
                try:
                    r = mp.findroot(g, M(float(x0)), tol=M(10) ** -50)
                except ValueError:
                    # bracketed bisection between scipy's answer ± 1 % (positive supports stay positive)
                    a0, b0 = M(float(x0)) * M("0.99"), M(float(x0)) * M("1.01")
                    if a0 > b0: a0, b0 = b0, a0
                    if a0 == b0: a0, b0 = a0 - 1, b0 + 1
                    r = mp.findroot(g, (a0, b0), solver="anderson", tol=M(10) ** -50)
            ref = sp.isf(t) if tail == "upper" else sp.ppf(t)
        if isinstance(r, mp.mpc): r = mp.re(r)  # findroot on betainc may return a 1e-66 imaginary part
        rv = float(r)
        if np.isfinite(rv) and abs(rv) > 1e-290 and np.isfinite(ref):
            assert abs(ref - rv) <= 1e-9 * abs(rv) + (1e-300 if disc else 0), (family, t, ref, rv)
        out.append(r)
    exp = {"values": [f(r) for r in out]}
    save(family, req, expected=exp)


# normal: centre, both tails, upper tail far out, quantiles incl. tiny p, NaN, ±Inf
case("normal_cdf", "normal", {}, "cdf", [-40, -10, -1.96, 0, 0.5, 3, 8.5, np.inf, -np.inf, np.nan])
case("normal_upper", "normal", {"mu": 2, "sigma": 0.5}, "cdf", [2, 4, 7, 12, 20], tail="upper")
case("normal_pdf", "normal", {"mu": -1, "sigma": 3}, "pdf", [-1, 0, 5, 50, -60])
case("normal_inv", "normal", {}, "inv", [1e-300, 1e-20, 0.025, 0.5, 0.975, 1 - 1e-12, 0, 1])
case("normal_inv_upper", "normal", {}, "inv", [1e-200, 1e-10, 0.3, 0.99], tail="upper")
case("normal_scalar", "normal", {}, "cdf", 1.0)
# t: small and large dof, upper tail, quantiles
case("t_cdf", "t", {"nu": 3}, "cdf", [-50, -2, -0.1, 0, 1, 4.5, 300])
case("t_upper_large_dof", "t", {"nu": 2500}, "cdf", [0.5, 3, 7, 12], tail="upper")
case("t_pdf", "t", {"nu": 1.5}, "pdf", [0, 1, -10, 1e3])
case("t_inv", "t", {"nu": 7}, "inv", [1e-15, 0.025, 0.5, 0.9, 0.999999])
case("t_inv_upper", "t", {"nu": 30}, "inv", [0.025, 1e-8], tail="upper")
# chi-square, F
case("chi2_cdf", "chi2", {"nu": 4}, "cdf", [0, 1e-8, 0.5, 4, 20, 100])
case("chi2_upper_large", "chi2", {"nu": 300}, "cdf", [250, 300, 400, 600], tail="upper")
case("chi2_inv", "chi2", {"nu": 1}, "inv", [1e-12, 0.05, 0.5, 0.95])
case("chi2_pdf", "chi2", {"nu": 6}, "pdf", [0, 0.5, 6, 40])
case("f_cdf", "f", {"nu1": 3, "nu2": 12}, "cdf", [0, 0.2, 1, 3.5, 50])
case("f_upper", "f", {"nu1": 5, "nu2": 40}, "cdf", [2.45, 10, 40], tail="upper")
case("f_inv", "f", {"nu1": 2, "nu2": 9}, "inv", [0.01, 0.5, 0.95])
case("f_pdf", "f", {"nu1": 4, "nu2": 7}, "pdf", [0.1, 1, 6])
# exponential, gamma, beta
case("exp_cdf_small", "exponential", {"mu": 2}, "cdf", [1e-12, 0.1, 2, 40])
case("exp_inv", "exponential", {"mu": 0.5}, "inv", [1e-15, 0.5, 0.999], tail=None)
case("gamma_cdf", "gamma", {"a": 2.5, "b": 3}, "cdf", [0.1, 5, 30])
case("gamma_large_shape", "gamma", {"a": 1e4, "b": 1e-2}, "cdf", [98, 100, 103], tail="upper")
case("gamma_pdf", "gamma", {"a": 0.5, "b": 2}, "pdf", [1e-6, 1, 10])
case("gamma_inv", "gamma", {"a": 3, "b": 1}, "inv", [0.001, 0.5, 0.999])
case("beta_cdf", "beta", {"a": 0.5, "b": 2}, "cdf", [0, 1e-10, 0.3, 0.9, 1])
case("beta_pdf", "beta", {"a": 2, "b": 5}, "pdf", [0.1, 0.5, 0.95])
case("beta_inv", "beta", {"a": 30, "b": 2}, "inv", [0.01, 0.5, 0.99])
# binomial, Poisson
case("binomial_pmf", "binomial", {"n": 20, "p": 0.3}, "pdf", [0, 3, 6, 20, 2.5])
case("binomial_cdf", "binomial", {"n": 50, "p": 0.1}, "cdf", [-1, 0, 4.7, 10, 50])
case("binomial_upper", "binomial", {"n": 1000, "p": 0.01}, "cdf", [10, 30, 60], tail="upper")
case("binomial_inv", "binomial", {"n": 30, "p": 0.6}, "inv", [0.0, 0.05, 0.5, 0.99])
case("poisson_pmf", "poisson", {"lambda": 3.5}, "pdf", [0, 2, 3, 15])
case("poisson_cdf", "poisson", {"lambda": 1e3}, "cdf", [900, 1000, 1100], tail=None)
case("poisson_upper", "poisson", {"lambda": 2}, "cdf", [10, 20], tail="upper")
case("poisson_inv", "poisson", {"lambda": 12}, "inv", [0.01, 0.5, 0.999])
# a matrix input keeps its shape
case("normal_matrix", "normal", {}, "cdf", [[-1, 0, 1], [2, 3, 4]], shape=(2, 3))
# errors
save("err_sigma", {"distribution": "normal", "parameters": {"sigma": -1}, "function": "cdf", "x": 0.0}, expected_error="E.VALIDATION.RANGE")
save("err_p_range", {"distribution": "normal", "function": "inv", "p": 1.5}, expected_error="E.VALIDATION.RANGE")
save("err_missing_param", {"distribution": "t", "function": "cdf", "x": 0.0}, expected_error="E.VALIDATION.SCHEMA")
save("err_unknown_param", {"distribution": "normal", "parameters": {"nu": 3}, "function": "cdf", "x": 0.0}, expected_error="E.VALIDATION.SCHEMA")
save("err_pdf_tail", {"distribution": "normal", "function": "pdf", "x": 0.0, "tail": "upper"}, expected_error="E.VALIDATION.OPTION_CONFLICT")
save("err_inv_with_x", {"distribution": "normal", "function": "inv", "x": 0.5}, expected_error="E.VALIDATION.SCHEMA")
save("err_binomial_n", {"distribution": "binomial", "parameters": {"n": 2.5, "p": 0.5}, "function": "cdf", "x": 1.0}, expected_error="E.VALIDATION.RANGE")
print(f"{OP}: {count} cases")
