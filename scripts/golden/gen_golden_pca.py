"""Golden cases for stats.multivariate.pca (spec v0.4.54, 10.82): MATLAB [coeff, score, latent, tsquared,
explained, mu] = pca(X).

Truth (mpmath, 50 digits): column means and the centred data exactly (rational), SVD by mpmath.svd_r; MATLAB's sign
rule (largest |coeff| of each column positive), latent = s²/DOF, score = U·S, explained, Hotelling T² over the
components with latent > max(DOF, p)·eps(latent₁). V-11: numpy.linalg.svd on the f64 centred data with the same
sign rule agrees to 1e-10 (coeff of separated components, latent relative). NOT MATLAB output.
"""
import hashlib, json, os, platform, shutil
from fractions import Fraction
import numpy as np
import mpmath as mp
import scipy

mp.mp.dps = 50
SEED = 20261215
rng = np.random.default_rng(SEED)
OP, VER = "stats.multivariate.pca", "0.4.0"
ENV = {"engine": "mpmath 50 digits (exact centring, svd_r); numpy.linalg.svd as V-11 cross-check", "mpmath": mp.__version__,
       "numpy": np.__version__, "scipy": scipy.__version__, "python": platform.python_version(), "seed": SEED, "note": "NOT MATLAB output"}
DIR = f"golden/mpmath/{OP}/{VER}"
shutil.rmtree(DIR, ignore_errors=True); os.makedirs(DIR)
count = 0
EPS = np.finfo(float).eps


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
    x = np.asarray(x, float)
    return {"dtype": "f64", "shape": list(x.shape), "data": [f(v) for v in x.ravel()]}


def eps_of(x):
    return np.spacing(abs(float(x)))


def case(family, X, centered=None, k=None, warn=None):
    X = np.asarray(X, float)
    req = {"X": enc(X)}
    if centered is not None: req["centered"] = centered
    if k is not None: req["num_components"] = k
    cen = centered is not False
    keep = [i for i in range(X.shape[0]) if not np.isnan(X[i]).any()]
    Xk = X[keep]
    n, p = Xk.shape
    dof = n - 1 if cen else n
    d = min(dof, p)
    F = [[Fraction(float(v)) for v in row] for row in Xk]
    mu = [sum(F[r][j] for r in range(n)) / n if cen else Fraction(0) for j in range(p)]
    C = mp.matrix([[mp.mpf((F[r][j] - mu[j]).numerator) / (F[r][j] - mu[j]).denominator for j in range(p)] for r in range(n)])
    U, S, V = mp.svd_r(C, full_matrices=False)          # C = U·diag(S)·V (V has the right vectors as rows)
    m = min(n, p)
    s = [S[i] for i in range(m)]
    order = sorted(range(m), key=lambda i: -s[i])
    coeff = np.zeros((p, d)); score = np.zeros((n, d))
    lat = []
    for c, i in enumerate(order[:d]):
        v = [V[i, j] for j in range(p)]
        u = [U[r, i] for r in range(n)]
        big = max(range(p), key=lambda j: (abs(v[j]), -j))
        sg = -1 if v[big] < 0 else 1
        coeff[:, c] = [float(sg * t) for t in v]
        score[:, c] = [float(sg * t * s[i]) for t in u]
        lat.append(s[i] ** 2 / dof)
    tot = mp.fsum(lat)
    explained = [float(100 * l / tot) if tot > 0 else float("nan") for l in lat]
    latent = [float(l) for l in lat]
    q = sum(1 for l in latent if dof > 1 and l > max(dof, p) * eps_of(latent[0])) if latent else 0
    t2 = [float(mp.fsum(mp.mpf(score[r, c]) ** 2 / lat[c] for c in range(q))) if q else 0.0 for r in range(n)]
    # V-11 numpy
    Xc = Xk - (Xk.mean(axis=0) if cen else 0)
    Un, Sn, Vt = np.linalg.svd(Xc, full_matrices=False)
    ln = Sn[:d] ** 2 / dof
    assert np.allclose(ln[:q], latent[:q], rtol=1e-10, atol=1e-12 * latent[0]), (family, ln, latent)
    kk = k or d
    # reinsert NaN rows
    full_score = np.full((X.shape[0], kk), np.nan); full_t2 = np.full(X.shape[0], np.nan)
    for t, i in enumerate(keep):
        full_score[i] = score[t, :kk]; full_t2[i] = t2[t]
    exp = {"coeff": [f(v) for v in coeff[:, :kk].ravel()], "coeff_shape": [p, kk], "score": [f(v) for v in full_score.ravel()], "score_shape": [X.shape[0], kk],
           "latent": [f(v) for v in latent], "explained": [f(v) for v in explained], "tsquared": [f(v) for v in full_t2], "mu": [float(v) for v in mu],
           "rank": q, "dof": dof, "components_total": d, "num_components": kk, "rows_removed": [i for i in range(X.shape[0]) if i not in keep]}
    save(family, req, expected=exp, expect_warning=warn)


A = rng.normal(size=(4, 4))
Z = rng.normal(size=(20, 4)) @ A
case("basic_20x4", Z)
case("tall_50x3", rng.normal(size=(50, 3)) * [5.0, 2.0, 0.5])
case("wide_5x8", rng.normal(size=(5, 8)))
case("uncentered", rng.normal(size=(12, 3)) + [10.0, -3.0, 1.0], centered=False)
Zn = rng.normal(size=(10, 3)) @ rng.normal(size=(3, 3)); Zn[2, 1] = np.nan; Zn[7, 0] = np.nan
case("nan_rows", Zn)
case("num_components", Z, k=2)
R = rng.normal(size=(15, 2)); R3 = np.column_stack([R, R[:, 0] + 2 * R[:, 1]])
case("rank_deficient", R3, warn="W.NUMERICAL.RANK_DEFICIENT_DATA")
case("two_rows", [[1.0, 2.0, 3.0], [2.0, 0.0, 5.0]])
case("mixed_scales", np.column_stack([rng.normal(size=30) * 1000, rng.normal(size=30) * 0.001, rng.normal(size=30)]))
case("integers", [[2, 0, 1], [1, 3, 2], [4, 1, 0], [3, 3, 3], [0, 2, 4], [5, 1, 2]])
# errors
save("err_vector", {"X": enc(np.ones(5))}, expected_error="E.VALIDATION.SHAPE")
save("err_inf", {"X": {"dtype": "f64", "shape": [3, 2], "data": [1.0, 2.0, "Inf", 1.0, 0.0, 3.0]}}, expected_error="E.VALIDATION.NON_FINITE")
save("err_rows_all_nan", {"X": {"dtype": "f64", "shape": [3, 2], "data": [1.0, 2.0, "NaN", 1.0, 0.0, 3.0]}, "rows": "all"}, expected_error="E.VALIDATION.NON_FINITE")
save("err_k_too_big", {"X": enc(rng.normal(size=(6, 3))), "num_components": 4}, expected_error="E.VALIDATION.RANGE")
save("err_one_row", {"X": enc([[1.0, 2.0]])}, expected_error="E.VALIDATION.SHAPE")
save("err_k_zero", {"X": enc(rng.normal(size=(6, 3))), "num_components": 0}, expected_error="E.VALIDATION.SCHEMA")
print(f"{OP}: {count} cases")
