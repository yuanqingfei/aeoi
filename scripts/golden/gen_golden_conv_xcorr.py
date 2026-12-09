"""Golden cases for signal.filter.conv and signal.spectral.xcorr (spec v0.4.44, 10.68–10.69).

Truth: exact rational arithmetic on the stored f64 data (each output element is a finite sum of products,
then — for xcorr — one division; the "normalized" scale has a square root, evaluated with mpmath at 60 digits).
Cross-checks only (V-11): numpy.convolve (full) and numpy.correlate(x, y, "full"). NOT MATLAB output.
Golden store: golden/mpmath/<op>/0.4.0 (V-3).
"""
import hashlib, json, os, platform, shutil, math
from fractions import Fraction as F
import numpy as np
import mpmath as mp

SEED = 20261209
rng = np.random.default_rng(SEED)
VER = "0.4.0"
mp.mp.dps = 60
ENV = {"engine": "mpmath", "dps": "exact-rational-on-stored-f64 (sqrt at 60 digits)", "mpmath": mp.__version__, "numpy": np.__version__,
       "python": platform.python_version(), "seed": SEED,
       "method": "exact Fraction sums of products of the stored f64 data (10.68 CO-2/CO-3, 10.69 XC-2/XC-4); numpy.convolve / numpy.correlate are cross-checks only (V-11)",
       "note": "exact truth on stored data; NOT MATLAB output"}


def canon(o):
    return json.dumps(o, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def enc(x):
    x = np.asarray(x, float)
    return {"dtype": "f64", "shape": list(x.shape), "data": [float(v) for v in np.ravel(x)]}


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


def conv_exact(u, v):
    n, m = len(u), len(v)
    fu, fv = [F(t) for t in u], [F(t) for t in v]
    c, a = [], []
    for k in range(n + m - 1):
        s, ab = F(0), F(0)
        for j in range(max(0, k - m + 1), min(k, n - 1) + 1):
            s += fu[j] * fv[k - j]
            ab += abs(fu[j] * fv[k - j])
        c.append(s)
        a.append(ab)
    return c, a


def conv_cases():
    sv = Saver("signal.filter.conv")

    def add(family, u, v, shape=None, expected_error=None, raw=None):
        req = raw or {"u": enc(u), "v": enc(v)}
        if shape:
            req["shape"] = shape
        if expected_error:
            sv.save(family, req, expected_error=expected_error)
            return
        u, v = [float(t) for t in u], [float(t) for t in v]
        n, m = len(u), len(v)
        c, a = conv_exact(u, v)
        cf = [float(t) for t in c]
        assert np.allclose(cf, np.convolve(u, v), rtol=1e-12, atol=1e-12 * max(1.0, max(float(t) for t in a))), family  # V-11
        sh = shape or "full"
        k0, ln = {"full": (0, n + m - 1), "same": (m // 2, n), "valid": (m - 1, max(n - m + 1, 0))}[sh]
        sel = slice(k0, k0 + ln)
        exp = {"c": {"dtype": "f64", "shape": [ln], "data": cf[sel]}, "shape": sh, "full_length": n + m - 1, "offset": k0}
        # per-element exact |terms| sum and term count, for the CO-4 bound check
        counts = [min(k, n - 1) - max(0, k - m + 1) + 1 for k in range(n + m - 1)]
        sv.save(family, req, expected=exp, extra={"abs_sums": [float(t) for t in a[sel]], "term_counts": counts[sel]})

    u = [1.0, 2.0, 3.0, 4.0]
    w = [1.0, 1.0, 1.0]
    add("full_small", u, w)
    add("same_odd", u, w, "same")
    add("valid_small", u, w, "valid")
    add("same_even_kernel", [1.0, 2.0, 3.0, 4.0, 5.0], [1.0, -1.0], "same")   # numpy 'same' starts at 0, MATLAB at 1
    add("same_kernel_longer", [1.0, 2.0], [1.0, 2.0, 3.0, 4.0], "same")
    add("valid_empty", [1.0], w, "valid")
    add("polynomial_product", [1.0, -3.0, 2.0], [2.0, 0.0, -1.0, 5.0])
    add("single_elements", [2.5], [-4.0])
    add("cancellation", [1e16, 1.0, -1e16], [1.0, 1.0, 1.0])
    add("moving_average", rng.normal(size=60), np.full(5, 0.2), "same")
    add("random_full", rng.normal(size=100), rng.normal(size=7))
    add("random_valid", rng.normal(size=80), rng.uniform(-1, 1, size=11), "valid")
    add("scales_mixed", rng.normal(size=30) * 10.0 ** rng.integers(-8, 8, size=30), rng.normal(size=4))
    # errors
    sv.save("nan_input", {"u": {"dtype": "f64", "shape": [2], "data": [1.0, "NaN"]}, "v": enc([1.0])}, expected_error="E.VALIDATION.NON_FINITE")
    sv.save("matrix_input", {"u": {"dtype": "f64", "shape": [2, 2], "data": [1.0, 2.0, 3.0, 4.0]}, "v": enc([1.0])}, expected_error="E.VALIDATION.SHAPE")
    sv.save("row_vector", {"u": {"dtype": "f64", "shape": [1, 3], "data": [1.0, 2.0, 3.0]}, "v": enc([1.0])}, expected_error="E.VALIDATION.SHAPE")
    sv.save("bad_shape", {"u": enc([1.0, 2.0]), "v": enc([1.0]), "shape": "central"}, expected_error="E.VALIDATION.SCHEMA")
    sv.save("empty", {"u": {"dtype": "f64", "shape": [0], "data": []}, "v": enc([1.0])}, expected_error="E.VALIDATION.SHAPE")
    sv.save("too_large", {"u": {"dtype": "f64", "shape": [10001], "data": [0.0] * 10001}, "v": {"dtype": "f64", "shape": [10001], "data": [0.0] * 10001}}, expected_error="E.RESOURCE.INPUT_TOO_LARGE")
    print(f"conv: {sv.count} ({sv.ok} ok, {sv.err} err)")


def xcorr_raw(x, y, m):
    n = len(x)
    if abs(m) >= n:
        return F(0), F(0), 0
    fx, fy = [F(t) for t in x], [F(t) for t in y]
    if m >= 0:
        terms = [fx[j + m] * fy[j] for j in range(n - m)]
    else:
        terms = [fx[j] * fy[j - m] for j in range(n + m)]
    return sum(terms, F(0)), sum((abs(t) for t in terms), F(0)), len(terms)


def to_mpf(fr):
    return mp.mpf(fr.numerator) / fr.denominator


def xcorr_cases():
    sv = Saver("signal.spectral.xcorr")

    def add(family, x, y=None, maxlag=None, scale=None, expected_error=None, raw=None):
        req = raw or {"x": enc(x)}
        if raw is None and y is not None:
            req["y"] = enc(y)
        if maxlag is not None:
            req["maxlag"] = maxlag
        if scale:
            req["scale"] = scale
        if expected_error:
            sv.save(family, req, expected_error=expected_error)
            return
        x = [float(t) for t in x]
        yy = x if y is None else [float(t) for t in y]
        padded = None
        n = max(len(x), len(yy))
        if len(x) < n:
            x, padded = x + [0.0] * (n - len(x)), "x"
        elif len(yy) < n:
            yy, padded = yy + [0.0] * (n - len(yy)), "y"
        ml = n - 1 if maxlag is None else maxlag
        sc = scale or "none"
        vals, abss, cnts = [], [], []
        if sc == "normalized":
            ex = sum((F(t) * F(t) for t in x), F(0))
            ey = sum((F(t) * F(t) for t in yy), F(0))
            d = mp.sqrt(to_mpf(ex) * to_mpf(ey))
        for m in range(-ml, ml + 1):
            r, a, k = xcorr_raw(x, yy, m)
            if sc == "none":
                v = float(r)
            elif sc == "biased":
                v = float(r / n)
            elif sc == "unbiased":
                v = 0.0 if abs(m) >= n else float(r / (n - abs(m)))
            else:
                v = float(to_mpf(r) / d)
            vals.append(v)
            abss.append(float(a))
            cnts.append(k)
        if ml == n - 1:   # V-11: numpy.correlate(x, y, 'full') = R_xy(m), m = −(N−1) … N−1
            nc = np.correlate(np.array(x), np.array(yy), "full")
            raw_vals = [float(xcorr_raw(x, yy, m)[0]) for m in range(-ml, ml + 1)]
            assert np.allclose(raw_vals, nc, rtol=1e-12, atol=1e-12 * max([1.0] + abss)), family
        exp = {"r": {"dtype": "f64", "shape": [len(vals)], "data": vals}, "lags": list(range(-ml, ml + 1)), "maxlag": ml,
               "scale": sc, "autocorrelation": y is None, "length": n, "zero_padded": padded}
        sv.save(family, req, expected=exp, extra={"abs_sums": abss, "term_counts": cnts})

    x = [1.0, 2.0, 3.0]
    add("auto_small", x)
    add("cross_small", x, [0.0, 1.0, 0.5])
    add("maxlag_short", rng.normal(size=20), maxlag=3)
    add("maxlag_beyond", x, maxlag=5)
    add("unequal_padded_y", x, [1.0, 0.0])
    add("unequal_padded_x", [1.0, -1.0], [2.0, 0.5, 0.25, 1.0])
    add("biased", x, scale="biased")
    add("unbiased", x, scale="unbiased")
    add("unbiased_beyond", x, maxlag=4, scale="unbiased")
    add("normalized_auto", x, scale="normalized")
    s = rng.normal(size=200)
    add("normalized_cross_delay", s, np.concatenate([np.zeros(5), s[:-5]]) + 0.1 * rng.normal(size=200), maxlag=20, scale="normalized")
    add("random_none", s, maxlag=15)
    add("random_biased", s, rng.normal(size=200), maxlag=10, scale="biased")
    add("random_unbiased", s, maxlag=10, scale="unbiased")
    add("cancellation", [1e16, 1.0, -1e16, 1.0], [1.0, 1.0, 1.0, 1.0])
    add("single_sample", [3.0], scale="normalized")
    # errors
    add("unequal_biased", x, [1.0, 2.0], scale="biased", expected_error="E.VALIDATION.SHAPE")
    add("zero_energy", [0.0, 0.0, 0.0], scale="normalized", expected_error="E.DOMAIN.ZERO_ENERGY")
    add("zero_energy_y", x, [0.0, 0.0, 0.0], scale="normalized", expected_error="E.DOMAIN.ZERO_ENERGY")
    sv.save("nan_input", {"x": {"dtype": "f64", "shape": [2], "data": [1.0, "NaN"]}}, expected_error="E.VALIDATION.NON_FINITE")
    sv.save("matrix_input", {"x": {"dtype": "f64", "shape": [2, 2], "data": [1.0, 2.0, 3.0, 4.0]}}, expected_error="E.VALIDATION.SHAPE")
    add("bad_scale", x, scale="coeff", expected_error="E.VALIDATION.SCHEMA")
    sv.save("negative_maxlag", {"x": enc(x), "maxlag": -1}, expected_error="E.VALIDATION.SCHEMA")
    print(f"xcorr: {sv.count} ({sv.ok} ok, {sv.err} err)")


if __name__ == "__main__":
    os.chdir(os.path.join(os.path.dirname(__file__), "..", ".."))
    conv_cases()
    xcorr_cases()
