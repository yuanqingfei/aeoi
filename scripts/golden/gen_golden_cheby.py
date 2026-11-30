"""Golden cases for signal.design.cheby1 and signal.design.cheby2 (spec v0.4.33, 10.52, 10.53).

Truth: an independent 50-digit mpmath implementation of the same construction (Chebyshev prototype, lp2*_zpk
transforms, prewarped bilinear transform, polynomial expansion). Before a case is stored, the truth is checked
against the defining property of the filter rather than against any engine (spec 7.1 V-11): stable poles,
|H|² = 10^(−r/10) at every edge, and for low/high/band types the equiripple bounds on a dense grid
(type I: 10^(−Rp/10) ≤ |H|² ≤ 1 in the passband; type II: |H|² ≤ 10^(−Rs/10) in the stopband).
scipy.signal.cheby1/cheby2 values are recorded, not compared. NOT MATLAB output.
"""
import hashlib, json, os, platform, shutil
import numpy as np
import scipy
from scipy import signal
import mpmath as mp

mp.mp.dps = 50
VER = "0.4.0"
ENV = {"engine": "mpmath (50 digits) / scipy.signal recorded", "scipy": scipy.__version__, "numpy": np.__version__, "mpmath": mp.__version__,
       "python": platform.python_version(), "note": "NOT MATLAB output"}
count = {}


def canon(o):
    return json.dumps(o, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def save(op, family, request, expected=None, expected_error=None, expect_warning=None):
    d = f"golden/mpmath/{op}/{VER}"
    case = {"spec": "aeoi/0.4", "operator": op, "operator_version": VER, "case_family": family, "request": request, "reference_env": ENV}
    if expected is not None: case["expected"] = expected
    if expected_error is not None: case["expected_error"] = expected_error
    if expect_warning: case["expect_warning"] = expect_warning
    h = hashlib.sha256(canon(case).encode()).hexdigest()[:12]
    json.dump(case, open(f"{d}/{family}_{h}.json", "w"), indent=1, ensure_ascii=False, allow_nan=False)
    count[op] = count.get(op, 0) + 1


def proto(kind, n, r):
    e2 = mp.power(10, mp.mpf(r) / 10) - 1
    ms = [mp.mpf(m) for m in range(-n + 1, n, 2)]
    if kind == 1:
        mu = mp.asinh(1 / mp.sqrt(e2)) / n
        p = [-mp.sinh(mu + 1j * mp.pi * m / (2 * n)) for m in ms]
        k = mp.re(mp.fprod([-x for x in p]))
        if n % 2 == 0:
            k = k / mp.sqrt(1 + e2)
        return [], p, k
    mu = mp.asinh(mp.sqrt(e2)) / n
    z = [1j / mp.sin(mp.pi * m / (2 * n)) for m in ms if m != 0]
    p = []
    for m in ms:
        q = -mp.exp(1j * mp.pi * m / (2 * n))
        p.append(1 / (mp.sinh(mu) * mp.re(q) + 1j * mp.cosh(mu) * mp.im(q)))
    k = mp.re(mp.fprod([-x for x in p]) / mp.fprod([-x for x in z]))
    return z, p, k


def transform(z, p, k, btype, w):
    deg = len(p) - len(z)
    if btype == "low":
        return [x * w[0] for x in z], [x * w[0] for x in p], k * w[0] ** deg
    if btype == "high":
        k = k * mp.re(mp.fprod([-x for x in z]) / mp.fprod([-x for x in p]))
        return [w[0] / x for x in z] + [mp.mpc(0)] * deg, [w[0] / x for x in p], k
    wo = mp.sqrt(w[0] * w[1]); bw = w[1] - w[0]
    split = lambda v: [x + mp.sqrt(x * x - wo * wo) for x in v] + [x - mp.sqrt(x * x - wo * wo) for x in v]
    if btype == "bandpass":
        return split([x * bw / 2 for x in z]) + [mp.mpc(0)] * deg, split([x * bw / 2 for x in p]), k * bw ** deg
    k = k * mp.re(mp.fprod([-x for x in z]) / mp.fprod([-x for x in p]))
    return split([bw / 2 / x for x in z]) + [1j * wo] * deg + [-1j * wo] * deg, split([bw / 2 / x for x in p]), k


def design(kind, n, r, btype, edges, analog):
    z, p, k = proto(kind, n, r)
    w = [mp.mpf(e) if analog else 4 * mp.tan(mp.pi * mp.mpf(e) / 2) for e in edges]
    z, p, k = transform(z, p, k, btype, w)
    if not analog:
        deg = len(p) - len(z)
        k = k * mp.re(mp.fprod([4 - x for x in z]) / mp.fprod([4 - x for x in p]))
        z = [(4 + x) / (4 - x) for x in z] + [mp.mpc(-1)] * deg
        p = [(4 + x) / (4 - x) for x in p]
    return z, p, k


def H2(z, p, k, x):
    return abs(k * mp.fprod([x - a for a in z]) / mp.fprod([x - b for b in p])) ** 2


def validate(kind, r, btype, edges, analog, z, p, k):
    """V-11: the defining properties of the filter, at 50 digits."""
    t = mp.power(10, -mp.mpf(r) / 10)
    assert all((mp.re(x) < 0) if analog else (abs(x) < 1) for x in p), "unstable truth"
    at = (lambda w: 1j * mp.mpf(w)) if analog else (lambda w: mp.exp(1j * mp.pi * mp.mpf(w)))
    for e in edges:
        g = H2(z, p, k, at(e))
        assert abs(g / t - 1) < mp.mpf(10) ** -30, ("edge", g, t)
    # dense grid: digital ω/π in (0, 1); analog ω in (0, 100·max edge)
    grid = [mp.mpf(j) / 1201 for j in range(1, 1201)] if not analog else [mp.mpf(edges[-1]) * mp.power(10, -2 + 4 * mp.mpf(j) / 1200) for j in range(1201)]
    lo, hi = edges[0], edges[-1]
    def band(w):  # True inside the passband (type I) / stopband (type II) region of the equiripple bound
        inside = (lo <= w <= hi) if len(edges) == 2 else None
        if btype == "low": return (w <= lo) if kind == 1 else (w >= lo)
        if btype == "high": return (w >= lo) if kind == 1 else (w <= lo)
        if btype == "bandpass": return inside if kind == 1 else not inside
        return (not inside) if kind == 1 else inside
    slack = mp.mpf(10) ** -25
    n_in = 0
    for w in grid:
        if not band(w):
            continue
        n_in += 1
        g = H2(z, p, k, at(w))
        if kind == 1:
            assert t * (1 - slack) <= g <= 1 + slack, ("passband ripple", w, g)
        else:
            assert g <= t * (1 + slack), ("stopband", w, g)
    assert n_in > 10


def poly(rts):
    c = [mp.mpc(1)]
    for x in rts:
        c = [a - x * b for a, b in zip(c + [0], [0] + c)]
    return c


def f64_ba_dev(z, p, k, analog, edges):
    """b/a expanded in f64 from the rounded zpk, against the true response (predicts W.NUMERICAL.ILL_CONDITIONED)."""
    zf = np.array([complex(x) for x in z]); pf = np.array([complex(x) for x in p])
    b = float(k) * np.real(np.poly(zf)) if len(zf) else np.array([float(k)]); a = np.real(np.poly(pf))
    if analog:
        w0 = float(np.prod(edges) ** (1 / len(edges)))
        pts = 1j * w0 * 10 ** np.linspace(-2, 2, 64)
        hb = np.polyval(b, pts) / np.polyval(a, pts)
    else:
        pts = np.exp(1j * np.pi * (np.arange(64) + 0.5) / 64)
        hb = np.polyval(b[::-1], 1 / pts) / np.polyval(a[::-1], 1 / pts)
    ht = np.array([complex(k * mp.fprod([mp.mpc(x) - q for q in z]) / mp.fprod([mp.mpc(x) - q for q in p])) for x in pts])
    return float(np.max(np.abs(hb - ht)) / np.max(np.abs(ht)))


def case(kind, family, req, expect_warning=None):
    op = f"signal.design.cheby{kind}"
    key = "passband_ripple_db" if kind == 1 else "stopband_attenuation_db"
    n = req["order"]; r = req[key]; analog = req.get("domain") == "analog"
    if analog:
        edges = req.get("cutoff_rad_s")
        if edges is None: edges = list(np.array(np.atleast_1d(req["cutoff_hz"]), float) * 2 * np.pi)
        edges = [float(e) for e in np.atleast_1d(edges)]
    elif "cutoff_hz" in req:
        edges = [float(e) for e in np.atleast_1d(np.array(req["cutoff_hz"], float) / (req["sample_rate_hz"] / 2))]
    else:
        edges = [float(e) for e in np.atleast_1d(req["cutoff_normalized"])]
    btype = req.get("type", "bandpass" if len(edges) == 2 else "low")
    z, p, k = design(kind, n, r, btype, edges, analog)
    validate(kind, r, btype, edges, analog, z, p, k)
    dev = f64_ba_dev(z, p, k, analog, edges)
    assert dev < 1e-10 or dev > 1e-6, (family, dev)
    assert (dev > 1e-6) == (expect_warning is not None), (family, dev)
    fn = signal.cheby1 if kind == 1 else signal.cheby2
    sz, sp, sk = fn(n, r, edges if len(edges) == 2 else edges[0], btype=btype, analog=analog, output="zpk")
    zt = [complex(x) for x in z]; pt = [complex(x) for x in p]
    def set_err(a, b):
        b = list(b); worst = 0.0
        for x in a:
            j = min(range(len(b)), key=lambda i: abs(x - b[i])); worst = max(worst, abs(x - b[j]) / max(1.0, abs(b[j]))); b.pop(j)
        return worst
    sc = max(set_err(list(sz), zt) if zt else 0.0, set_err(list(sp), pt), abs(float(sk) - float(k)) / abs(float(k)))
    bt = [float(mp.re(k * v)) for v in poly(z)] if z else [float(k)]
    at = [float(mp.re(v)) for v in poly(p)]
    exp = {"z_true": [[v.real, v.imag] for v in zt], "p_true": [[v.real, v.imag] for v in pt], "k_true": float(k), "b_true": bt, "a_true": at,
           "type": btype, "edges": edges, "analog": analog, "edge_gain_target": float(mp.power(10, -mp.mpf(r) / 10)),
           "kind": kind, "ripple_db": r, "f64_ba_response_deviation": dev, "scipy_zpk_error": sc}
    save(op, family, req, exp, expect_warning=expect_warning)


for op in ("signal.design.cheby1", "signal.design.cheby2"):
    d = f"golden/mpmath/{op}/{VER}"; shutil.rmtree(d, ignore_errors=True); os.makedirs(d)

# ---- cheby1
for n in (1, 2, 3, 4, 6, 8):
    case(1, "low_normalized", {"order": n, "passband_ripple_db": 1.0, "cutoff_normalized": 0.3})
case(1, "low_hz", {"order": 4, "passband_ripple_db": 0.5, "cutoff_hz": 50.0, "sample_rate_hz": 1000.0})
case(1, "tiny_ripple", {"order": 4, "passband_ripple_db": 1e-6, "cutoff_normalized": 0.3})
case(1, "large_ripple", {"order": 5, "passband_ripple_db": 10.0, "cutoff_normalized": 0.4})
case(1, "near_nyquist", {"order": 5, "passband_ripple_db": 1.0, "cutoff_normalized": 0.95})
case(1, "high", {"order": 5, "type": "high", "passband_ripple_db": 3.0, "cutoff_normalized": 0.2})
case(1, "bandpass", {"order": 3, "passband_ripple_db": 1.0, "cutoff_hz": [8.0, 12.0], "sample_rate_hz": 100.0})
case(1, "bandstop", {"order": 4, "type": "bandstop", "passband_ripple_db": 0.5, "cutoff_normalized": [0.2, 0.5]})
case(1, "analog_low", {"order": 4, "domain": "analog", "passband_ripple_db": 1.0, "cutoff_rad_s": 2.0})
case(1, "analog_high_hz", {"order": 3, "domain": "analog", "type": "high", "passband_ripple_db": 2.0, "cutoff_hz": 10.0})
case(1, "analog_bandpass", {"order": 2, "domain": "analog", "passband_ripple_db": 1.0, "cutoff_rad_s": [1.0, 4.0]})
case(1, "high_order_low_cutoff_warns", {"order": 20, "passband_ripple_db": 1.0, "cutoff_normalized": 0.02}, expect_warning="W.NUMERICAL.ILL_CONDITIONED")
save("signal.design.cheby1", "missing_ripple", {"order": 4, "cutoff_normalized": 0.3}, expected_error="E.VALIDATION.SCHEMA")
save("signal.design.cheby1", "zero_ripple", {"order": 4, "passband_ripple_db": 0.0, "cutoff_normalized": 0.3}, expected_error="E.VALIDATION.SCHEMA")
save("signal.design.cheby1", "no_cutoff", {"order": 4, "passband_ripple_db": 1.0}, expected_error="E.VALIDATION.OPTION_CONFLICT")
save("signal.design.cheby1", "above_nyquist", {"order": 4, "passband_ripple_db": 1.0, "cutoff_hz": 600.0, "sample_rate_hz": 1000.0}, expected_error="E.DOMAIN.ABOVE_NYQUIST")
save("signal.design.cheby1", "band_one_value", {"order": 4, "type": "bandstop", "passband_ripple_db": 1.0, "cutoff_normalized": 0.3}, expected_error="E.VALIDATION.SHAPE")
save("signal.design.cheby1", "order_too_high", {"order": 31, "passband_ripple_db": 1.0, "cutoff_normalized": 0.3}, expected_error="E.VALIDATION.RANGE")

# ---- cheby2
for n in (1, 2, 3, 4, 5, 8):
    case(2, "low_normalized", {"order": n, "stopband_attenuation_db": 40.0, "cutoff_normalized": 0.3})
case(2, "low_hz", {"order": 6, "stopband_attenuation_db": 60.0, "cutoff_hz": 100.0, "sample_rate_hz": 1000.0})
case(2, "small_attenuation", {"order": 4, "stopband_attenuation_db": 0.1, "cutoff_normalized": 0.3})
case(2, "deep_attenuation", {"order": 7, "stopband_attenuation_db": 120.0, "cutoff_normalized": 0.5})
case(2, "near_nyquist", {"order": 5, "stopband_attenuation_db": 40.0, "cutoff_normalized": 0.95})
case(2, "high", {"order": 5, "type": "high", "stopband_attenuation_db": 50.0, "cutoff_normalized": 0.2})
case(2, "bandpass", {"order": 3, "stopband_attenuation_db": 40.0, "cutoff_hz": [8.0, 12.0], "sample_rate_hz": 100.0})
case(2, "bandstop", {"order": 4, "type": "bandstop", "stopband_attenuation_db": 40.0, "cutoff_normalized": [0.2, 0.5]})
case(2, "analog_low", {"order": 4, "domain": "analog", "stopband_attenuation_db": 40.0, "cutoff_rad_s": 2.0})
case(2, "analog_high", {"order": 3, "domain": "analog", "type": "high", "stopband_attenuation_db": 30.0, "cutoff_rad_s": 2.0})
case(2, "analog_bandstop", {"order": 3, "domain": "analog", "type": "bandstop", "stopband_attenuation_db": 40.0, "cutoff_rad_s": [5.0, 6.0]})
case(2, "high_order_low_cutoff_warns", {"order": 20, "stopband_attenuation_db": 40.0, "cutoff_normalized": 0.02}, expect_warning="W.NUMERICAL.ILL_CONDITIONED")
save("signal.design.cheby2", "missing_attenuation", {"order": 4, "cutoff_normalized": 0.3}, expected_error="E.VALIDATION.SCHEMA")
save("signal.design.cheby2", "negative_attenuation", {"order": 4, "stopband_attenuation_db": -40.0, "cutoff_normalized": 0.3}, expected_error="E.VALIDATION.SCHEMA")
save("signal.design.cheby2", "two_cutoff_forms", {"order": 4, "stopband_attenuation_db": 40.0, "cutoff_normalized": 0.3, "cutoff_hz": 30.0, "sample_rate_hz": 200.0}, expected_error="E.VALIDATION.OPTION_CONFLICT")
save("signal.design.cheby2", "wn_is_one", {"order": 4, "stopband_attenuation_db": 40.0, "cutoff_normalized": 1.0}, expected_error="E.DOMAIN.ABOVE_NYQUIST")
save("signal.design.cheby2", "band_reversed", {"order": 4, "stopband_attenuation_db": 40.0, "cutoff_normalized": [0.5, 0.2]}, expected_error="E.VALIDATION.RANGE")
save("signal.design.cheby2", "rad_s_digital", {"order": 4, "stopband_attenuation_db": 40.0, "cutoff_rad_s": 2.0}, expected_error="E.VALIDATION.OPTION_CONFLICT")
print("cheby golden:", count)

ex = {"signal.design.cheby1": {"request.json": {"order": 4, "passband_ripple_db": 0.5, "cutoff_hz": 50.0, "sample_rate_hz": 1000.0},
                               "request.analog.json": {"order": 3, "domain": "analog", "passband_ripple_db": 1.0, "cutoff_rad_s": 10.0},
                               "request.error.json": {"order": 4, "cutoff_hz": 50.0, "sample_rate_hz": 1000.0}},
      "signal.design.cheby2": {"request.json": {"order": 6, "stopband_attenuation_db": 60.0, "cutoff_hz": 100.0, "sample_rate_hz": 1000.0},
                               "request.bandstop.json": {"order": 4, "type": "bandstop", "stopband_attenuation_db": 40.0, "cutoff_hz": [48.0, 52.0], "sample_rate_hz": 1000.0},
                               "request.error.json": {"order": 6, "stopband_attenuation_db": 60.0, "cutoff_hz": 600.0, "sample_rate_hz": 1000.0}}}
for op, files in ex.items():
    os.makedirs(f"examples/{op}", exist_ok=True)
    for name, req in files.items():
        open(f"examples/{op}/{name}", "w").write(json.dumps(req, indent=2, ensure_ascii=False) + "\n")
print("examples written")
