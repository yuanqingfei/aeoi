"""Golden cases for stats.regression.fitlm (spec v0.4.57, 10.86).

Reference values are computed for the stored f64 observations with mpmath (60 digits): the normal
equations V^T V b = V^T y are solved directly and every statistic (se, t, p, R², adjusted R², RMSE,
SSE/SST/SSR, F, p_F) is recomputed from that solution.  numpy/scipy are an independent cross-check.
Rows containing NaN are skipped exactly as in the operator.  NOT MATLAB output.
"""
import hashlib
import json
import math
import os
import platform
import shutil

import numpy as np
import scipy
from scipy import stats as sst
import mpmath as mp

mp.mp.dps = 60
SEED = 20261215
rng = np.random.default_rng(SEED)
OP, VER = "stats.regression.fitlm", "0.4.0"
ENV = {
    "engine": "mpmath 60 digits (normal equations, t/F via regularized incomplete beta) with numpy/scipy cross-check",
    "numpy": np.__version__,
    "scipy": scipy.__version__,
    "mpmath": mp.__version__,
    "python": platform.python_version(),
    "seed": SEED,
    "note": "NOT MATLAB output",
}
DIR = f"golden/mpmath/{OP}/{VER}"
shutil.rmtree(DIR, ignore_errors=True)
os.makedirs(DIR)


def canon(o):
    return json.dumps(o, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


count = 0


def save(family, request, expected=None, expected_error=None, **extra):
    global count
    case = {
        "spec": "aeoi/0.4",
        "operator": OP,
        "operator_version": VER,
        "case_family": family,
        "request": request,
        "reference_env": ENV,
    }
    if expected is not None:
        case["expected"] = expected
    if expected_error is not None:
        case["expected_error"] = expected_error
    case.update(extra)
    h = hashlib.sha256(canon(case).encode()).hexdigest()[:12]
    with open(f"{DIR}/{family}_{h}.json", "w") as f:
        json.dump(case, f, indent=1, ensure_ascii=False, allow_nan=False)
    count += 1


def numfield(v):
    if isinstance(v, str):
        return v
    v = float(v)
    if math.isnan(v):
        return "NaN"
    if math.isinf(v):
        return "Inf" if v > 0 else "-Inf"
    return v


def enc(M):
    A = np.asarray(M, float)
    return {"dtype": "f64", "shape": list(A.shape), "data": [numfield(float(x)) for x in A.ravel()]}


def fnum(x):
    if isinstance(x, str):
        return {"NaN": math.nan, "Inf": math.inf, "-Inf": -math.inf}[x]
    return float(x)


def mpf(x):
    return mp.mpf(float(x))


def betainc_reg(a, b, x):
    return mp.betainc(a, b, 0, x, regularized=True)


def mp2num(x):
    if mp.isnan(x):
        return "NaN"
    if mp.isinf(x):
        return "Inf" if x > 0 else "-Inf"
    return float(x)


def fit_truth(y, X, intercept):
    y = np.asarray(y, float).ravel()
    X = np.asarray(X, float)
    if X.ndim == 1:
        X = X.reshape(-1, 1)
    rows = [i for i in range(len(y)) if math.isfinite(y[i]) and np.all(np.isfinite(X[i]))]
    yu = y[rows]
    Xu = X[rows]
    m, p = Xu.shape
    p_est = p + (1 if intercept else 0)
    V = np.column_stack([np.ones(m), Xu]) if intercept else Xu
    Vm = mp.matrix([[mpf(v) for v in row] for row in V])
    ym = mp.matrix([mpf(v) for v in yu])
    b = mp.lu_solve(Vm.T * Vm, Vm.T * ym)
    r = ym - Vm * b
    sse = mp.fsum([r[i] ** 2 for i in range(m)])
    df = m - p_est
    s2 = sse / df
    rmse = mp.sqrt(s2)
    cov = s2 * mp.inverse(Vm.T * Vm)
    se = [mp.sqrt(cov[i, i]) for i in range(p_est)]
    tvals, pvals = [], []
    for i in range(p_est):
        if se[i] == 0:
            if b[i] == 0:
                tv = mp.nan
            else:
                tv = mp.inf if b[i] > 0 else -mp.inf
        else:
            tv = b[i] / se[i]
        if mp.isnan(tv):
            pv = mp.nan
        elif mp.isinf(tv):
            pv = mp.mpf(0)
        else:
            pv = betainc_reg(mp.mpf(df) / 2, mp.mpf("0.5"), mp.mpf(df) / (mp.mpf(df) + tv * tv))
        tvals.append(tv)
        pvals.append(pv)
    ybar = mp.fsum(ym) / m if intercept else mp.mpf(0)
    if intercept:
        tss = mp.fsum([(ym[i] - ybar) ** 2 for i in range(m)])
    else:
        tss = mp.fsum([ym[i] ** 2 for i in range(m)])
    yhat = [ym[i] - r[i] for i in range(m)]
    if intercept:
        ssr = mp.fsum([(yhat[i] - ybar) ** 2 for i in range(m)])
    else:
        ssr = mp.fsum([yhat[i] ** 2 for i in range(m)])
    r2 = 1 - sse / tss if tss > 0 else mp.nan
    adj = 1 - (mp.mpf(m - 1) / mp.mpf(df)) * (sse / tss) if tss > 0 else mp.nan
    if s2 > 0:
        f = (ssr / p) / s2
    elif ssr > 0:
        f = mp.inf
    else:
        f = mp.nan
    if mp.isnan(f):
        pf = mp.nan
    elif mp.isinf(f):
        pf = mp.mpf(0)
    else:
        pf = betainc_reg(mp.mpf(df) / 2, mp.mpf(p) / 2, mp.mpf(df) / (mp.mpf(df) + p * f))
    return {
        "b": [float(b[i]) for i in range(p_est)],
        "std_errors": [mp2num(se[i]) for i in range(p_est)],
        "t": [mp2num(tvals[i]) for i in range(p_est)],
        "p_values": [mp2num(pvals[i]) for i in range(p_est)],
        "r_squared": mp2num(r2),
        "adjusted_r_squared": mp2num(adj),
        "rmse": mp2num(rmse),
        "sse": mp2num(sse),
        "sst": mp2num(tss),
        "ssr": mp2num(ssr),
        "dof": df,
        "n_parameters": p_est,
        "f_statistic": mp2num(f),
        "f_p_value": mp2num(pf),
        "rows_used": m,
        "skipped_rows": len(y) - m,
        "terms": (["(Intercept)"] if intercept else []) + [f"x{j}" for j in range(1, p + 1)],
        "has_intercept": bool(intercept),
    }, (yu, Xu)


def scipy_check(y, X, intercept, truth):
    yu, Xu = X
    m, p = Xu.shape
    V = np.column_stack([np.ones(m), Xu]) if intercept else Xu
    p_est = V.shape[1]
    D = np.linalg.norm(V, axis=0)
    bs, *_ = np.linalg.lstsq(V / D, yu, rcond=None)
    b = bs / D
    r = yu - V @ b
    s2 = float(r @ r) / (m - p_est)
    Vs = V / D
    cov_s = s2 * np.linalg.inv(Vs.T @ Vs)
    se = np.sqrt(np.diag(cov_s)) / D
    t = b / se
    pv = 2 * sst.t.sf(np.abs(t), m - p_est)
    ybar = yu.mean() if intercept else 0.0
    tss = float(np.sum((yu - ybar) ** 2)) if intercept else float(np.sum(yu**2))
    yhat = yu - r
    ssr = float(np.sum((yhat - ybar) ** 2)) if intercept else float(np.sum(yhat**2))
    r2 = 1 - float(r @ r) / tss
    f = (ssr / p) / s2
    fp = sst.f.sf(f, p, m - p_est)
    checks = [
        ("b", b, truth["b"]),
        ("se", se, truth["std_errors"]),
        ("t", t, truth["t"]),
        ("p", pv, truth["p_values"]),
    ]
    for name, got, want in checks:
        wa = np.array([fnum(v) for v in want], float)
        if not np.allclose(got, wa, rtol=2e-10, atol=1e-12):
            return False, name
    if not abs(r2 - fnum(truth["r_squared"])) <= 2e-10 * max(1, abs(fnum(truth["r_squared"]))):
        return False, "r2"
    if math.isfinite(fnum(truth["f_statistic"])) and not abs(f - fnum(truth["f_statistic"])) <= 2e-9 * max(1, abs(fnum(truth["f_statistic"]))):
        return False, "f"
    return True, ""


def case(family, y, X, intercept=True, *, flagged=None, warning=None, x_as_vector=False, add_nan_rows=None,
         scipy_check_enabled=True, stat_tolerance=None):
    y = np.asarray(y, float).ravel()
    X = np.asarray(X, float)
    if X.ndim == 1:
        X = X.reshape(-1, 1)
    if add_nan_rows:
        y = y.copy()
        X = X.copy()
        for row, col in add_nan_rows:
            if col is None:
                y[row] = np.nan
            else:
                X[row, col] = np.nan
    truthd, (yu, Xu) = fit_truth(y, X, intercept)
    reqX = X.ravel().tolist() if (x_as_vector and X.shape[1] == 1) else X
    req = {"y": enc(y), "X": {"dtype": "f64", "shape": [len(X)] if (x_as_vector and X.shape[1] == 1) else list(X.shape),
                              "data": [numfield(float(v)) for v in np.asarray(reqX, float).ravel()]}}
    if intercept is False:
        req["intercept"] = False
    if scipy_check_enabled and not flagged:
        ok, why = scipy_check(None, (yu, Xu), intercept, truthd)
        if not ok:
            print(f"  note: numpy/scipy cross-check mismatch on {family}: {why}")
    extra = {}
    if stat_tolerance is not None:
        truthd["stat_tolerance"] = stat_tolerance
    if flagged:
        extra["expect_postcondition_failed"] = flagged
    if warning:
        extra["expect_warning"] = warning
    save(family, req, truthd, **extra)


# ------------------------------------------------------------------ ordinary regressions
n = 24
X = rng.normal(size=(n, 3))
y = 2.0 + 0.5 * X[:, 0] - 1.2 * X[:, 1] + 0.3 * X[:, 2] + 0.4 * rng.normal(size=n)
case("basic", y, X)
case("no_intercept", y, X, intercept=False)
case("nan_rows", y, X, add_nan_rows=[(3, 1), (7, None), (11, 2)])
case("one_predictor_vector", 1.0 + 2.0 * X[:, 0] + 0.2 * rng.normal(size=n), X[:, 0], x_as_vector=True)
case("one_predictor_column", 1.0 + 2.0 * X[:, 0] + 0.2 * rng.normal(size=n), X[:, 0].reshape(-1, 1))
Xg = np.column_stack([X[:, 0] * 1e-6, X[:, 1], X[:, 2] * 1e6])
yg = 1.5 + 2.0e6 * Xg[:, 0] + 0.7 * Xg[:, 1] - 3.0e-6 * Xg[:, 2] + 0.25 * rng.normal(size=n)
case("graded_columns", yg, Xg)
Xl = np.column_stack([X[:, 0] * 1e8, X[:, 1] * 1e8])
yl = -5.0e8 + 1.3e-8 * Xl[:, 0] - 2.1e-8 * Xl[:, 1] + 1.0e7 * rng.normal(size=n)
case("large_scale", yl, Xl)

# ------------------------------------------------------------------ degenerate: exact fit / constant response
xe = np.array([0.0, 1.0, 2.0, 3.0, 4.0, 5.0])
ye = 3.0 + 2.0 * xe
case("exact_fit", ye, xe.reshape(-1, 1), flagged=["statistics_resolved"], scipy_check_enabled=False)
case("exact_fit_no_intercept", 2.0 * xe, xe.reshape(-1, 1), intercept=False, flagged=["statistics_resolved"], scipy_check_enabled=False)
Xc = rng.normal(size=(8, 2))
case("constant_response", np.ones(8), Xc, flagged=["statistics_resolved"], scipy_check_enabled=False)
case("constant_response_no_intercept", np.ones(8), Xc, intercept=False, scipy_check_enabled=False)

# ------------------------------------------------------------------ no-intercept convention with a constant column
Xconst = np.column_stack([np.ones(n), X[:, :2]])
yconst = 1.0 + 0.4 * X[:, 0] - 0.2 * X[:, 1] + 0.3 * rng.normal(size=n)
case("constant_column_without_intercept", yconst, Xconst, intercept=False)

# ------------------------------------------------------------------ ill-conditioned but full rank
base = rng.normal(size=n)
Xill = np.column_stack([base, base + 1e-11 * rng.normal(size=n), rng.normal(size=n)])
yill = 1.0 + 0.8 * base + 0.5 * Xill[:, 1] - 0.3 * Xill[:, 2] + 0.2 * rng.normal(size=n)
case("ill_conditioned_warns", yill, Xill, warning="W.NUMERICAL.ILL_CONDITIONED", flagged=["statistics_resolved"], scipy_check_enabled=False, stat_tolerance=1e-5)

# ------------------------------------------------------------------ errors
save("missing_X", {"y": enc(y)}, expected_error="E.VALIDATION.SCHEMA")
save("bad_intercept", {"y": enc(y), "X": enc(X), "intercept": "yes"}, expected_error="E.VALIDATION.SCHEMA")
save("y_2d", {"y": {"dtype": "f64", "shape": [n, 1], "data": enc(y)["data"]}, "X": enc(X)}, expected_error="E.VALIDATION.SHAPE")
save("X_row_mismatch", {"y": enc(y), "X": enc(X[:-1])}, expected_error="E.VALIDATION.SHAPE")
save("X_3d", {"y": enc(y), "X": {"dtype": "f64", "shape": [2, 2, 2], "data": [1.0] * 8}}, expected_error="E.VALIDATION.SHAPE")
save("too_few_rows", {"y": enc([1.0, 2.0, 3.0]), "X": enc([[1.0, 2.0], [2.0, 3.0], [3.0, 4.0]])}, expected_error="E.VALIDATION.SHAPE")
save("rank_deficient_intercept", {"y": enc(y), "X": enc(np.column_stack([np.ones(n), X[:, 0], 2.0 * X[:, 0]]))}, expected_error="E.VALIDATION.RANK_DEFICIENT")
save("rank_deficient_constant", {"y": enc(y), "X": enc(np.column_stack([np.ones(n), X[:, :2]]))}, expected_error="E.VALIDATION.RANK_DEFICIENT")
save("inf_y", {"y": {"dtype": "f64", "shape": [n], "data": ["Inf"] + enc(y)["data"][1:]}, "X": enc(X)}, expected_error="E.VALIDATION.NON_FINITE")
save("complex_X", {"y": enc(y), "X": {"dtype": "c128", "shape": [2, 2], "data": [[1.0, 0.0], [1.0, 0.0], [0.0, 1.0], [0.0, 1.0]]}}, expected_error="E.VALIDATION.DTYPE")

# ------------------------------------------------------------------ examples (requests + reference truth)
E = f"examples/{OP}"
os.makedirs(E, exist_ok=True)
x1 = np.array([1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0])
x2 = np.array([2.0, 1.0, 4.0, 3.0, 6.0, 5.0, 8.0, 7.0])
X_ex = np.column_stack([x1, x2])
y_ex = np.array([2.2, 3.9, 5.1, 6.3, 8.0, 8.9, 11.1, 12.0])
X_nan = X_ex.copy(); y_nan = y_ex.copy()
X_nan[2, 1] = np.nan
y_nan[5] = np.nan
X_err = np.column_stack([x1, 2.0 * x1])
ex = {
    "request.json": {"y": enc(y_ex), "X": enc(X_ex)},
    "request.no_intercept.json": {"y": enc(y_ex), "X": enc(X_ex), "intercept": False},
    "request.nan_rows.json": {"y": enc(y_nan), "X": enc(X_nan)},
    "request.error.json": {"y": enc(y_ex), "X": enc(X_err)},
}
ref = {"note": "mpmath 60 digits for the stored f64 observations; numpy/scipy cross-check; NOT MATLAB output"}
for name, req in ex.items():
    with open(f"{E}/{name}", "w") as f:
        json.dump(req, f, indent=2, ensure_ascii=False)
        f.write("\n")
    if name == "request.error.json":
        continue
    yv = np.array([fnum(v) for v in req["y"]["data"]], float)
    Xv = np.array([fnum(v) for v in req["X"]["data"]], float).reshape(req["X"]["shape"])
    truthd, _ = fit_truth(yv, Xv, req.get("intercept", True))
    ref[name] = truthd
with open(f"{E}/reference.python-control.json", "w") as f:
    json.dump(ref, f, indent=1, ensure_ascii=False)
    f.write("\n")

print("fitlm golden:", count)
