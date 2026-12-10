#!/usr/bin/env python3
"""Golden cases for stats.describe.cov and stats.describe.histcounts (spec v0.4.46, 10.72–10.73).

Truth:
  cov       — exact rational means, deviations and sums of products of the stored f64 data, one exact division;
              correlation r_ij = c_ij / sqrt(c_ii c_jj) with mpmath at 40 digits (then MATLAB's clamp / unit diagonal).
  histcounts— edges by the HC-3 formula in f64 (normative), then counting by exact comparisons.
Cross-checks only (V-11): numpy.cov / numpy.corrcoef; numpy.histogram (counts away from edges).
NOT MATLAB output. Golden store: golden/mpmath/<op>/0.4.0 (V-3).
"""
import hashlib, json, math, os, platform, shutil
from fractions import Fraction as F
import numpy as np
import mpmath as mp

mp.mp.dps = 40
os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
SEED = 20261211
rng = np.random.default_rng(SEED)
VER = "0.4.0"
ENV = {"engine": "mpmath", "mpmath": mp.__version__, "dps": "exact-rational-on-stored-f64 (sqrt at 40 digits)", "numpy": np.__version__,
       "python": platform.python_version(), "seed": SEED,
       "method": "exact Fraction covariance on the stored data, mpmath square roots for correlation; histogram edges by the normative HC-3 f64 formula and exact counting; numpy is a V-11 cross-check only",
       "note": "exact / high-precision truth; NOT MATLAB output"}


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
        self.err += expected_error is not None
        self.ok += expected_error is None


def enc(a):
    a = np.asarray(a, float)
    return {"dtype": "f64", "shape": list(a.shape), "data": [nf(v) for v in a.ravel()]}


# ============================================================================================ cov
def cov_truth(cols, sample, correlation):
    p, n = len(cols), len(cols[0])
    if n == 0:
        return [[math.nan] * p for _ in range(p)], [math.nan] * p
    finite = [all(math.isfinite(v) for v in c) for c in cols]
    fc = [[F(v) for v in c] if finite[i] else None for i, c in enumerate(cols)]
    means = [float(sum(c, F(0)) / n) if c is not None else (sum(cols[i]) / n) for i, c in enumerate(fc)]
    div = (n - 1) if (sample and n > 1) else n
    C = [[None] * p for _ in range(p)]
    for i in range(p):
        for j in range(p):
            if fc[i] is None or fc[j] is None:
                C[i][j] = None   # NaN
                continue
            mi, mj = sum(fc[i], F(0)) / n, sum(fc[j], F(0)) / n
            C[i][j] = F(0) if n == 1 else sum(((a - mi) * (b - mj) for a, b in zip(fc[i], fc[j])), F(0)) / div
    if not correlation:
        return [[math.nan if C[i][j] is None else float(C[i][j]) for j in range(p)] for i in range(p)], means
    R = [[math.nan] * p for _ in range(p)]
    for i in range(p):
        for j in range(p):
            if C[i][j] is None or C[i][i] == 0 or C[j][j] == 0:
                continue
            r = mp.mpf(C[i][j].numerator) / C[i][j].denominator / mp.sqrt(mp.mpf(C[i][i].numerator) / C[i][i].denominator * mp.mpf(C[j][j].numerator) / C[j][j].denominator)
            v = float(r)
            v = max(-1.0, min(1.0, v))
            R[i][j] = 1.0 if i == j else v
    return R, means


def cov_cases():
    sv = Saver("stats.describe.cov")

    def add(family, x, y=None, kind=None, normalization=None, nanflag=None, warn=False):
        x = np.asarray(x, float)
        req = {"x": enc(x)}
        if y is not None:
            req["y"] = enc(y)
        for k, v in (("kind", kind), ("normalization", normalization), ("nanflag", nanflag)):
            if v:
                req[k] = v
        if x.ndim == 1:
            cols = [list(x)]
        else:
            cols = [list(x[:, j]) for j in range(x.shape[1])]
        if y is not None:
            cols.append(list(np.asarray(y, float)))
        n_all = len(cols[0])
        if nanflag == "omitrows":
            keep = [all(not math.isnan(c[k]) for c in cols) for k in range(n_all)]
            cols = [[v for v, kk in zip(c, keep) if kk] for c in cols]
        n = len(cols[0])
        sample = normalization != "population"
        corr = kind == "correlation"
        M, means = cov_truth(cols, sample, corr)
        if n >= 2 and all(all(math.isfinite(v) for v in c) for c in cols):   # V-11
            A = np.array(cols)
            ref = np.corrcoef(A) if corr else np.cov(A, ddof=1 if sample else 0)
            ref = np.atleast_2d(ref)
            with np.errstate(invalid="ignore"):
                assert np.allclose(np.array(M), ref, rtol=1e-10, atol=1e-12 * max(1.0, float(np.nanmax(np.abs(ref)))), equal_nan=True), family
        p = len(cols)
        exp = {"matrix": {"dtype": "f64", "shape": [p, p], "data": [nf(v) for row in M for v in row]},
               "kind": kind or "covariance", "means": [nf(v) for v in means], "n_observations": n, "n_rows_omitted": n_all - n,
               "n_variables": p, "two_vectors": y is not None, "normalization": normalization or "sample", "nanflag": nanflag or "includenan"}
        sv.save(family, req, expected=exp, extra={"expected_warnings": ["W.DOMAIN.ZERO_VARIANCE"]} if warn else None)

    X = rng.normal(size=(30, 4)) @ np.array([[1, 0.5, 0, 0], [0, 1, 0.3, 0], [0, 0, 1, -0.7], [0, 0, 0, 1.0]])
    add("random_cov", X)
    add("random_corr", X, kind="correlation")
    add("population", X, normalization="population")
    add("one_variable", rng.normal(size=20))
    add("two_vectors", [1.0, 2.0, 4.0, 7.0], [2.0, 1.0, 0.0, -3.0])
    add("two_vectors_corr", [1.0, 2.0, 4.0, 7.0], [2.0, 1.0, 0.0, -3.0], kind="correlation")
    add("perfect_correlation", [[1.0, 2.0], [2.0, 4.0], [3.0, 6.0], [4.0, 8.0]], kind="correlation")
    add("offset_cancellation", 1e9 + rng.normal(size=(25, 3)))
    add("single_observation", [[1.0, 2.0, 3.0]] * 1 + [[2.0, 2.0, 5.0]], normalization="sample")
    nanX = X[:12].copy()
    nanX[3, 1] = np.nan
    nanX[7, 3] = np.nan
    add("nan_includenan", nanX)
    add("nan_omitrows", nanX, nanflag="omitrows")
    add("nan_omitrows_corr", nanX, kind="correlation", nanflag="omitrows")
    add("constant_column_corr", [[1.0, 5.0], [2.0, 5.0], [3.0, 5.0]], kind="correlation", warn=True)
    # errors
    sv.save("row_vector", {"x": enc(np.array([[1.0, 2.0, 3.0]]))}, expected_error="E.VALIDATION.SHAPE")
    sv.save("matrix_with_y", {"x": enc(np.ones((3, 2))), "y": enc([1.0, 2.0, 3.0])}, expected_error="E.VALIDATION.OPTION_CONFLICT")
    sv.save("y_length", {"x": enc([1.0, 2.0, 3.0]), "y": enc([1.0, 2.0])}, expected_error="E.VALIDATION.SHAPE")
    sv.save("bad_kind", {"x": enc([1.0, 2.0]), "kind": "spearman"}, expected_error="E.VALIDATION.SCHEMA")
    sv.save("three_d", {"x": {"dtype": "f64", "shape": [1, 1, 2], "data": [1.0, 2.0]}}, expected_error="E.VALIDATION.SHAPE")
    print(f"cov: {sv.count} ({sv.ok} ok, {sv.err} err)")


# ============================================================================================ histcounts
def uniform_edges(lo, hi, nb):
    w = (hi - lo) / nb
    e = [lo + k * w for k in range(nb + 1)]
    e[0], e[nb] = lo, hi
    return e


def hist_cases():
    sv = Saver("stats.describe.histcounts")

    def add(family, x, nbins=None, edges=None, limits=None, normalization=None):
        x = np.asarray(x, float)
        req = {"x": enc(x)}
        if nbins is not None:
            req["nbins"] = nbins
        if edges is not None:
            req["edges"] = enc(edges)
        if limits is not None:
            req["bin_limits"] = limits
        if normalization:
            req["normalization"] = normalization
        flat = [float(v) for v in x.ravel()]
        if edges is not None:
            e, src = [float(v) for v in edges], "edges"
        elif limits is not None:
            e, src = uniform_edges(limits[0], limits[1], nbins), "bin_limits"
        else:
            fin = [v for v in flat if math.isfinite(v)]
            lo, hi = min(fin), max(fin)
            if lo == hi:
                lo, hi = lo - 0.5, hi + 0.5
            e, src = uniform_edges(lo, hi, nbins), "data_range"
        nb = len(e) - 1
        counts = [0] * nb
        bins = []
        n_nan = n_below = n_above = 0
        for v in flat:
            if math.isnan(v):
                n_nan += 1; bins.append(-1); continue
            if v < e[0]:
                n_below += 1; bins.append(-1); continue
            if v > e[-1]:
                n_above += 1; bins.append(-1); continue
            k = nb - 1 if v == e[-1] else max(i for i in range(nb) if e[i] <= v)
            counts[k] += 1
            bins.append(k)
        N = len(flat) - n_nan
        widths = [e[k + 1] - e[k] for k in range(nb)]
        cum = np.cumsum(counts).tolist()
        norm = normalization or "count"
        vals = {"count": [float(c) for c in counts], "probability": [c / N for c in counts], "pdf": [c / (N * w) for c, w in zip(counts, widths)],
                "countdensity": [c / w for c, w in zip(counts, widths)], "cumcount": [float(c) for c in cum], "cdf": [c / N for c in cum]}[norm]
        fin_e = all(math.isfinite(v) for v in e)
        if fin_e:   # V-11: numpy.histogram on the same edges, values strictly inside
            inside = [v for v in flat if math.isfinite(v) and e[0] <= v <= e[-1]]
            nc, _ = np.histogram(inside, bins=np.array(e))
            assert list(nc) == counts, (family, list(nc), counts)
        exp = {"values": {"dtype": "f64", "shape": [nb], "data": [nf(v) for v in vals]}, "counts": counts, "edges": [nf(v) for v in e], "bin": bins,
               "normalization": norm, "edges_source": src, "n_counted": sum(counts), "n_nan": n_nan, "n_below": n_below, "n_above": n_above,
               "normalization_denominator": float(N)}
        sv.save(family, req, expected=exp)

    data = rng.normal(size=200)
    add("normal_nbins", data, nbins=10)
    add("normal_pdf", data, nbins=12, normalization="pdf")
    add("probability_limits", data, nbins=8, limits=[-2.0, 2.0], normalization="probability")
    add("edges_integers", [1, 2, 2, 3, 3, 3, 4, 4, 4, 4], edges=[0.5, 1.5, 2.5, 3.5, 4.5])
    add("right_edge_closed", [0.0, 1.0, 2.0, 3.0], edges=[0.0, 1.0, 2.0, 3.0])
    add("inf_edges", [-1e300, -5.0, 0.0, 5.0, 1e300], edges=[-math.inf, 0.0, math.inf])
    add("nan_and_outside", [np.nan, -3.0, 0.1, 0.2, 0.9, 7.0, np.nan], edges=[0.0, 0.5, 1.0], normalization="probability")
    add("cdf", data, nbins=5, normalization="cdf")
    add("cumcount_countdensity", [0.1, 0.2, 0.25, 1.5, 3.9], edges=[0.0, 0.5, 2.0, 4.0], normalization="countdensity")
    add("cumcount", [0.1, 0.2, 0.25, 1.5, 3.9], edges=[0.0, 0.5, 2.0, 4.0], normalization="cumcount")
    add("all_equal", [3.0, 3.0, 3.0], nbins=4)
    add("matrix_input", rng.uniform(size=(5, 6)), nbins=3)
    # errors
    sv.save("no_binning", {"x": enc([1.0, 2.0])}, expected_error="E.VALIDATION.OPTION_CONFLICT")
    sv.save("both_binnings", {"x": enc([1.0, 2.0]), "nbins": 2, "edges": enc([0.0, 1.0, 2.0])}, expected_error="E.VALIDATION.OPTION_CONFLICT")
    sv.save("edges_and_limits", {"x": enc([1.0, 2.0]), "edges": enc([0.0, 1.0, 2.0]), "bin_limits": [0.0, 2.0]}, expected_error="E.VALIDATION.OPTION_CONFLICT")
    sv.save("edges_not_increasing", {"x": enc([1.0]), "edges": enc([0.0, 2.0, 1.0])}, expected_error="E.VALIDATION.GRID")
    sv.save("bad_limits", {"x": enc([1.0]), "nbins": 3, "bin_limits": [2.0, 1.0]}, expected_error="E.VALIDATION.RANGE")
    sv.save("no_finite_data", {"x": {"dtype": "f64", "shape": [2], "data": ["NaN", "Inf"]}, "nbins": 3}, expected_error="E.VALIDATION.SHAPE")
    sv.save("nan_edge", {"x": enc([1.0]), "edges": {"dtype": "f64", "shape": [2], "data": [0.0, "NaN"]}}, expected_error="E.VALIDATION.NON_FINITE")
    print(f"histcounts: {sv.count} ({sv.ok} ok, {sv.err} err)")


if __name__ == "__main__":
    cov_cases()
    hist_cases()
