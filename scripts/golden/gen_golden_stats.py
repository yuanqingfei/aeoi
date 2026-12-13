"""Golden cases for stats.describe.moments and stats.describe.quantile (spec v0.4.39, 10.59–10.60;
skewness / kurtosis / mode v0.4.52: exact central moments, 60-digit mpmath for the roots, scipy.stats cross-check).

Truth: exact rational arithmetic on the stored f64 data (mean, two-pass second moment,
Hyndman–Fan type 5 / Hazen interpolation). numpy is a cross-check only (V-11), with
quantile(..., method="hazen"). NOT MATLAB output.
Golden store: golden/mpmath/<op>/0.4.0 (V-3).
"""
import hashlib, json, os, platform, shutil, math
from fractions import Fraction
import numpy as np

SEED = 20261201
rng = np.random.default_rng(SEED)
U = 2.0 ** -53
VER = "0.4.0"
ENV = {"engine": "mpmath", "dps": "exact-rational-on-stored-f64", "numpy": np.__version__,
       "python": platform.python_version(), "seed": SEED,
       "method": "exact Fraction mean / variance and type-5 quantile of the stored f64 data; numpy used only as a cross-check (V-11, quantile method=hazen)",
       "note": "exact truth on stored data; numpy recorded for comparison; NOT MATLAB output"}


def canon(o):
    return json.dumps(o, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def nf(x):
    if isinstance(x, str):
        return x
    if isinstance(x, Fraction):
        x = float(x)
    x = float(x)
    if math.isnan(x):
        return "NaN"
    if math.isinf(x):
        return "Inf" if x > 0 else "-Inf"
    return x


def enc(x, allow_nan=False):
    x = np.asarray(x, float)
    data = []
    for v in np.ravel(x, order="C"):
        if allow_nan or np.isfinite(v):
            data.append(nf(float(v)))
        else:
            data.append(nf(float(v)))
    return {"dtype": "f64", "shape": list(x.shape), "data": data}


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


def fr(x):
    """f64 value as a Fraction (exact)."""
    return Fraction(float(x))


def slice_rows(arr, dim, omit_nan):
    """Yield used observations per slice (MATLAB dim, 1-based). arr is 1-D or 2-D."""
    a = np.atleast_1d(np.asarray(arr, float))
    if a.ndim == 1:
        slices = [a]
    elif dim == 1:
        slices = [a[:, j] for j in range(a.shape[1])]
    else:
        slices = [a[i, :] for i in range(a.shape[0])]
    out = []
    for s in slices:
        if not omit_nan and np.any(np.isnan(s)):
            out.append(("nan", s))
        else:
            used = s[~np.isnan(s)] if omit_nan else s
            out.append(("ok", used))
    return out


def mean_var(used, sample):
    if used is None:
        return math.nan, math.nan, math.nan, 0
    xs = [float(v) for v in np.asarray(used, float)]
    n = len(xs)
    if n == 0:
        return math.nan, math.nan, math.nan, 0
    if any(not math.isfinite(v) for v in xs):
        # IEEE path: do not use Fractions of Inf
        mu = sum(xs) / n
        if n == 1 and sample:
            st = math.nan if not math.isfinite(xs[0]) else 0.0
            return mu, st, st, n
        ssq = sum((v - mu) ** 2 for v in xs)
        den = (n - 1) if sample else n
        var = ssq / den
        return mu, math.sqrt(var) if var >= 0 and math.isfinite(var) else var, var, n
    s = sum((fr(v) for v in xs), Fraction(0))
    mu = s / n
    if n == 1 and sample:
        return mu, Fraction(0), Fraction(0), n
    ssq = sum((fr(v) - mu) ** 2 for v in xs)
    den = (n - 1) if sample else n
    var = ssq / den
    std = var.sqrt() if hasattr(var, 'sqrt') else Fraction(var)  # Fraction has no sqrt; keep var exact, std as float later
    # exact std is sqrt of exact var; store both as Fraction (var) and float(std) via math.sqrt(float) only in expected
    return mu, var, var, n  # std filled later


def true_moments(x, dim, omit_nan, sample):
    rows = slice_rows(x, dim, omit_nan)
    means, stds, vars_, ns = [], [], [], []
    for kind, used in rows:
        if kind == "nan":
            means.append("NaN"); stds.append("NaN"); vars_.append("NaN"); ns.append(int(len(used))); continue
        xs = np.asarray(used, float)
        if xs.size == 0:
            means.append("NaN"); stds.append("NaN"); vars_.append("NaN"); ns.append(0); continue
        if np.any(~np.isfinite(xs)):
            mu, std, var, n = mean_var(xs, sample)
            means.append(nf(mu)); stds.append(nf(std)); vars_.append(nf(var)); ns.append(n)
            continue
        mu, var, _, n = mean_var(xs, sample)
        means.append(mu)
        vars_.append(var)
        stds.append(var)  # marker; converted in pack
        ns.append(n)
    return means, stds, vars_, ns


def pack_stat(vals, as_std=False):
    """vals are Fraction, float, or 'NaN'/'Inf'."""
    out = []
    for v in vals:
        if isinstance(v, str):
            out.append(v)
        elif isinstance(v, Fraction):
            if as_std:
                # sqrt of exact non-negative fraction via float is the published truth? Better: float(sqrt(float)) is not exact.
                # Store float of exact var's square root computed from Fraction via ** 0.5 in high precision? Use math.sqrt(float(v)) and also store var exactly as float.
                # For conformance the runner recomputes with Fraction, so expected is a hint.
                fv = float(v)
                out.append(nf(math.sqrt(fv) if fv >= 0 else math.nan))
            else:
                out.append(nf(float(v)))
        else:
            out.append(nf(v))
    return out


def default_dim(x):
    a = np.atleast_1d(np.asarray(x, float))
    if a.ndim == 1:
        return 1
    m, n = a.shape
    if m > 1:
        return 1
    if n > 1:
        return 2
    return 1


def type5(sorted_xs, p):
    n = len(sorted_xs)
    if n == 0:
        return math.nan
    if n == 1:
        return fr(sorted_xs[0])
    # k = floor(n p + 1/2)
    nP = fr(n) * fr(p)
    k = int(math.floor(float(nP) + 0.5))
    # use exact: floor(n*p+1/2) with fractions
    k = int((nP + Fraction(1, 2)))  # Fraction.__int__ truncates toward 0; nP>=0 so = floor
    if k <= 0:
        return fr(sorted_xs[0])
    if k >= n:
        return fr(sorted_xs[-1])
    w = nP - (fr(k) - Fraction(1, 2))
    return fr(sorted_xs[k - 1]) + w * (fr(sorted_xs[k]) - fr(sorted_xs[k - 1]))


def true_quantiles(x, dim, omit_nan, probs):
    rows = slice_rows(x, dim, omit_nan)
    medians, qrows, ns = [], [], []
    for kind, used in rows:
        if kind == "nan":
            medians.append("NaN")
            qrows.append(["NaN"] * len(probs) if probs is not None else [])
            ns.append(int(len(used)))
            continue
        xs = [float(v) for v in np.asarray(used, float)]
        if not xs:
            medians.append("NaN")
            qrows.append(["NaN"] * len(probs) if probs is not None else [])
            ns.append(0)
            continue
        if any(not math.isfinite(v) for v in xs):
            xs_s = sorted(xs)
            med = float(type5(xs_s, 0.5)) if all(math.isfinite(v) for v in xs) else float('nan') if any(math.isnan(v) for v in xs) else float(type5(xs_s, 0.5))
            # type5 with Inf: use float path
            def t5f(p):
                n = len(xs_s)
                if n == 1:
                    return xs_s[0]
                k = int(math.floor(n * p + 0.5))
                if k <= 0:
                    return xs_s[0]
                if k >= n:
                    return xs_s[-1]
                w = n * p - (k - 0.5)
                return xs_s[k - 1] + w * (xs_s[k] - xs_s[k - 1])
            medians.append(nf(t5f(0.5)))
            qrows.append([nf(t5f(p)) for p in (probs or [])])
            ns.append(len(xs))
            continue
        xs_s = sorted(xs)
        medians.append(type5(xs_s, 0.5))
        qrows.append([type5(xs_s, p) for p in (probs or [])])
        ns.append(len(xs))
    return medians, qrows, ns


# ------------------------------ V-11 checks
def close(a, b, tol=64 * U, tag=""):
    def tof(v):
        if isinstance(v, str):
            if v == "NaN":
                return math.nan
            if v == "Inf":
                return math.inf
            if v == "-Inf":
                return -math.inf
        if isinstance(v, Fraction):
            return float(v)
        return float(v)
    fa, fb = tof(a), tof(b)
    if math.isnan(fa) and math.isnan(fb):
        return
    if math.isinf(fa) and math.isinf(fb) and (fa > 0) == (fb > 0):
        return
    scale = max(abs(fb), 1.0)
    if abs(fa - fb) > tol * scale + 1e-18:
        raise SystemExit(f"V-11 {tag}: {fa} vs {fb} (tol {tol})")


# ---- v0.4.52: skewness / kurtosis / mode (SM-8 … SM-10)
import mpmath as mp
mp.mp.dps = 60


def true_higher(used, corrected):
    """Exact central moments of the stored data; skewness = m3/m2^1.5 and kurtosis = m4/m2² at 60 digits (MATLAB, flag 1 / 0)."""
    xs = [float(v) for v in used]
    n = len(xs)
    if n == 0 or any(not math.isfinite(v) for v in xs) or all(v == xs[0] for v in xs):
        return "NaN", "NaN", None, 0.0
    mu = sum((fr(v) for v in xs), Fraction(0)) / n
    m2 = sum((fr(v) - mu) ** 2 for v in xs) / n
    m3 = sum((fr(v) - mu) ** 3 for v in xs) / n
    m4 = sum((fr(v) - mu) ** 4 for v in xs) / n
    M = lambda f: mp.mpf(f.numerator) / f.denominator
    g1 = M(m3) / M(m2) ** mp.mpf(1.5)
    g2 = M(m4) / M(m2) ** 2
    if corrected:
        g1 = g1 * mp.sqrt((n - 1) * n) / (n - 2) if n >= 3 else mp.nan
        g2 = 3 + mp.mpf(n - 1) / ((n - 2) * (n - 3)) * ((n + 1) * g2 - 3 * (n - 1)) if n >= 4 else mp.nan
    amax = max(abs(v) for v in xs)
    resolved = U * amax / math.sqrt(float(m2)) <= 1e-8
    f = lambda v: "NaN" if mp.isnan(v) else float(v)
    return f(g1), f(g2), resolved, higher_tol(n, amax, float(m2), float(g1) if not mp.isnan(g1) else 0.0, float(g2) if not mp.isnan(g2) else 0.0, corrected)


def higher_tol(n, amax, m2, g1, g2, corrected):
    """SM-10 budget for skewness / kurtosis: the mean's rounding (≤ u·max|x|) moves g1 by ~3δ/σ and g2 by ~4|g1|δ/σ;
    the Dot2 sums and the final divisions add a few u·(|g| + 1). The bias correction multiplies the error of g2 by
    (n−1)(n+1)/((n−2)(n−3))."""
    r = 1.0 + amax / math.sqrt(m2)
    k = 64 * U * r * (4 + abs(g1) + abs(g2))
    if corrected and n >= 4:
        k *= (n - 1) * (n + 1) / ((n - 2) * (n - 3))
    elif corrected and n >= 3:
        k *= math.sqrt((n - 1) * n) / (n - 2)
    return k


def true_mode(raw):
    xs = sorted(float(v) + 0.0 for v in raw if not math.isnan(float(v)))
    if not xs:
        return "NaN", 0
    best, bn, k = xs[0], 0, 0
    while k < len(xs):
        j = k
        while j < len(xs) and xs[j] == xs[k]:
            j += 1
        if j - k > bn:
            best, bn = xs[k], j - k
        k = j
    return nf(best), bn


def raw_slices(arr, dim):
    a = np.atleast_1d(np.asarray(arr, float))
    if a.ndim == 1:
        return [a]
    return [a[:, j] for j in range(a.shape[1])] if dim == 1 else [a[i, :] for i in range(a.shape[0])]


def moments_cases():
    sv = Saver("stats.describe.moments")

    def add(family, x, dim=None, nanflag="includenan", normalization="sample", bias_correction=False, **err):
        req = {"x": enc(x, allow_nan=True)}
        if bias_correction:
            req["bias_correction"] = True
        if dim is not None:
            req["dim"] = dim
        if nanflag != "includenan":
            req["nanflag"] = nanflag
        if normalization != "sample":
            req["normalization"] = normalization
        if err:
            sv.save(family, req, expected_error=err["expected_error"])
            return
        a = np.array(x, float)
        d = dim if dim is not None else default_dim(a)
        means, stds, vars_, ns = true_moments(a, d, nanflag == "omitnan", normalization == "sample")
        em = pack_stat(means)
        ev = pack_stat(vars_)
        es = pack_stat(vars_, as_std=True)
        # V-11: skip ill-conditioned / single-observation cases where numpy disagrees by design
        # (cancelling sums lose low-order bits; n=1 sample std is 0 here and NaN in numpy).
        omit = nanflag == "omitnan"
        axis = None if a.ndim == 1 else d - 1
        skip_v11 = family in ("cancelling", "singleton_dim", "scalar") or (normalization == "sample" and a.size == 1)
        if not skip_v11 and not np.any(~np.isfinite(a)):
            kw = dict(axis=axis, keepdims=False) if axis is not None else {}
            ddof = 1 if normalization == "sample" else 0
            if omit:
                close(em[0] if len(em) == 1 else em, np.nanmean(a, **kw) if axis is not None or omit else np.mean(a, **kw), tag=family+" mean")
            else:
                nm = np.mean(a, **kw)
                ns_ = np.std(a, ddof=ddof, **kw)
                if a.ndim == 1:
                    close(em[0], nm, tag=family+" mean")
                    close(es[0], ns_, tag=family+" std")
                else:
                    nmm = np.atleast_1d(nm).ravel()
                    nss = np.atleast_1d(ns_).ravel()
                    for i in range(len(em)):
                        close(em[i], nmm[i], tag=f"{family} mean[{i}]")
                        close(es[i], nss[i], tag=f"{family} std[{i}]")
        def one_or_list(vs):
            return vs[0] if len(vs) == 1 else vs
        sk, ku, mo, mc, ht, unresolved = [], [], [], [], [], False
        for (kind, used), raw in zip(slice_rows(a, d, omit), raw_slices(a, d)):
            if kind == "nan":
                g1, g2, res, tl = "NaN", "NaN", None, 0.0
            else:
                g1, g2, res, tl = true_higher(used, bias_correction)
            ht.append(tl)
            if res is False:
                unresolved = True
            sk.append(g1); ku.append(g2)
            m_, c_ = true_mode(raw); mo.append(m_); mc.append(c_)
        # V-11: scipy.stats skew / kurtosis (fisher=False) / mode on clean, resolved slices
        from scipy import stats as sst
        for (kind, used), g1, g2 in zip(slice_rows(a, d, omit), sk, ku):
            if kind == "ok" and isinstance(g1, float) and isinstance(g2, float) and np.all(np.isfinite(used)) and not unresolved:
                close(g1, sst.skew(used, bias=not bias_correction), tol=1e-9, tag=family + " skew")
                close(g2, sst.kurtosis(used, fisher=False, bias=not bias_correction), tol=1e-9, tag=family + " kurt")
        expected = {"mean": one_or_list(em), "std": one_or_list(es), "var": one_or_list(ev),
                    "skewness": one_or_list(sk), "kurtosis": one_or_list(ku), "mode": one_or_list(mo), "mode_count": one_or_list(mc), "higher_tol": ht,
                    "n_used": one_or_list(ns), "nanflag": nanflag, "normalization": normalization, "dim": d, "bias_correction": bias_correction}
        sv.save(family, req, expected=expected, extra={"expect_postcondition_failed": ["higher_moments_resolved"]} if unresolved else None)

    add("simple_1234", [1.0, 2.0, 3.0, 4.0])
    add("simple_1234_pop", [1.0, 2.0, 3.0, 4.0], normalization="population")
    add("scalar", [7.0])
    add("cancelling", [1e16, 1.0, -1e16])
    add("row_vector", np.array([[1.0, 2.0, 3.0, 4.0]]))
    add("col_vector", np.array([[1.0], [2.0], [3.0], [4.0]]))
    add("matrix_dim1", np.array([[1.0, 2.0, 3.0], [4.0, 5.0, 6.0]]))
    add("matrix_dim2", np.array([[1.0, 2.0, 3.0], [4.0, 5.0, 6.0]]), dim=2)
    add("includenan", [1.0, np.nan, 3.0])
    add("omitnan", [1.0, np.nan, 3.0], nanflag="omitnan")
    add("all_nan_omit", [np.nan, np.nan], nanflag="omitnan")
    add("plus_inf", [1.0, np.inf])
    add("mixed_inf", [np.inf, -np.inf])
    add("ones", np.ones(16))
    x = rng.normal(size=64)
    add("random64", x)
    x = rng.normal(size=(5, 4))
    add("random_matrix", x)
    add("tiny", [1e-20, 2e-20, 3e-20])
    add("singleton_dim", np.array([[1.0, 2.0, 3.0]]), dim=1)  # each col has 1 element, sample std 0
    # v0.4.52: skewness / kurtosis / mode
    x = rng.exponential(size=200)
    add("skewed_exponential", x)
    add("skewed_exponential_corrected", x, bias_correction=True)
    add("kurtosis_t", rng.standard_t(5, size=300), bias_correction=True)
    add("corrected_n3", [1.0, 2.0, 7.0], bias_correction=True)        # skewness defined, kurtosis NaN (n < 4)
    add("corrected_n2", [1.0, 2.0], bias_correction=True)             # both NaN
    add("mode_ties_smallest", [3.0, 1.0, 3.0, 1.0, 2.0])
    add("mode_neg_zero", [-0.0, 0.0, 5.0])
    add("mode_ignores_nan", [2.0, np.nan, np.nan, np.nan, 2.0, 4.0])
    add("matrix_higher_dim2", rng.gamma(2.0, size=(3, 40)), dim=2)
    add("large_offset", 1e6 + rng.normal(size=50))                   # σ / max|x| ≈ 1e-6: still resolved
    add("near_constant", [1.0, 1.0 + 2.0 ** -52, 1.0, 1.0 + 2 * 2.0 ** -52, 1.0])  # spread ≈ ulp: unresolved (SM-10)
    add("constant_skew_nan", [0.1, 0.1, 0.1])                       # mean exact, var 0, skewness 0/0
    # errors
    add("empty", np.zeros(0), expected_error="E.VALIDATION.SHAPE")
    add("bad_dim", [1.0, 2.0, 3.0], dim=2, expected_error="E.VALIDATION.RANGE")
    print(f"moments: {sv.count} ({sv.ok} ok, {sv.err} err)")


def quantile_cases():
    sv = Saver("stats.describe.quantile")

    def add(family, x, dim=None, nanflag="includenan", probabilities=None, percentiles=None, **err):
        req = {"x": enc(x, allow_nan=True)}
        if dim is not None:
            req["dim"] = dim
        if nanflag != "includenan":
            req["nanflag"] = nanflag
        if probabilities is not None:
            req["probabilities"] = probabilities
        if percentiles is not None:
            req["percentiles"] = percentiles
        if err:
            sv.save(family, req, expected_error=err["expected_error"])
            return
        a = np.array(x, float)
        d = dim if dim is not None else default_dim(a)
        if probabilities is not None:
            probs = list(probabilities)
        elif percentiles is not None:
            probs = [p / 100.0 for p in percentiles]
        else:
            probs = None
        medians, qrows, ns = true_quantiles(a, d, nanflag == "omitnan", probs or [])
        em = pack_stat(medians)
        # V-11 hazen
        if probs is not None and not np.any(~np.isfinite(a)) and a.ndim == 1 and nanflag == "includenan":
            nq = np.quantile(a, probs, method="hazen")
            for i, p in enumerate(probs):
                close(pack_stat(qrows[0])[i], nq[i], tag=f"{family} q[{p}]")
            close(em[0], np.quantile(a, 0.5, method="hazen"), tag=family+" median")
        def one_or_list(vs):
            return vs[0] if len(vs) == 1 else vs
        expected = {"median": one_or_list(em), "n_used": one_or_list(ns), "nanflag": nanflag, "dim": d, "method": "matlab_type5"}
        if probs is None:
            expected["quantiles"] = None
            expected["probabilities"] = None
        else:
            # pack qrows: one slice → list of k; many slices + dim 1 → we'll leave as list-of-lists and let the rule recompute
            if len(qrows) == 1:
                pq = pack_stat(qrows[0])
                expected["quantiles"] = pq[0] if len(pq) == 1 else pq
            else:
                expected["quantiles"] = [pack_stat(r) for r in qrows]
            expected["probabilities"] = probs
        sv.save(family, req, expected=expected)

    add("median_only", [1.0, 2.0, 3.0, 4.0, 5.0])
    add("quartiles_1234", [1.0, 2.0, 3.0, 4.0], probabilities=[0.25, 0.5, 0.75])
    add("quartiles_percentiles", [1.0, 2.0, 3.0, 4.0], percentiles=[25.0, 50.0, 75.0])
    add("odd_five", [1.0, 2.0, 3.0, 4.0, 5.0], probabilities=[0.25, 0.5, 0.75])
    add("unsorted", [5.0, 1.0, 4.0, 2.0, 3.0], probabilities=[0.0, 0.5, 1.0])
    add("endpoints", [10.0, 20.0, 30.0], probabilities=[0.0, 1.0])
    add("below_p1", [1.0, 2.0, 3.0, 4.0], probabilities=[0.05])  # p < 0.5/n → min
    add("single", [7.0], probabilities=[0.0, 0.5, 1.0])
    add("duplicates", [1.0, 1.0, 1.0, 2.0], probabilities=[0.25, 0.5, 0.75])
    add("matrix_dim1", np.array([[1.0, 2.0], [3.0, 4.0], [5.0, 6.0]]), probabilities=[0.5])
    add("matrix_dim2", np.array([[1.0, 2.0, 3.0, 4.0], [5.0, 6.0, 7.0, 8.0]]), dim=2, probabilities=[0.25, 0.75])
    add("includenan", [1.0, np.nan, 3.0], probabilities=[0.5])
    add("omitnan", [1.0, np.nan, 3.0], nanflag="omitnan", probabilities=[0.5])
    add("all_nan_omit", [np.nan, np.nan], nanflag="omitnan")
    x = rng.normal(size=32)
    add("random32", x, probabilities=[0.1, 0.5, 0.9])
    add("both_conflict", [1.0, 2.0], probabilities=[0.5], percentiles=[50.0], expected_error="E.VALIDATION.OPTION_CONFLICT")
    add("p_out_of_range", [1.0, 2.0, 3.0], probabilities=[1.5], expected_error="E.VALIDATION.SCHEMA")
    add("empty", np.zeros(0), expected_error="E.VALIDATION.SHAPE")
    add("bad_dim", [1.0, 2.0, 3.0], dim=2, expected_error="E.VALIDATION.RANGE")
    print(f"quantile: {sv.count} ({sv.ok} ok, {sv.err} err)")


if __name__ == "__main__":
    os.chdir(os.path.join(os.path.dirname(__file__), "..", ".."))
    moments_cases()
    quantile_cases()
