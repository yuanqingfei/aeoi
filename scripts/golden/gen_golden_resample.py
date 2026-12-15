"""Golden cases for signal.rate.resample (spec v0.4.54, 10.81): MATLAB resample(x, p, q, n, beta).

Truth (mpmath, 50 digits): the MATLAB filter h_k = (1/P)·sinc(k/P)·kaiser_k(β) (P = max(p, q); firls on the bands
[0 2fc 2fc 1] with equal weights is the truncated ideal low-pass), scaled so Σh = p, then the aligned upfirdn
sums of the f64 data. V-11: scipy.signal.upfirdn with the same (f64) filter, sliced by MATLAB's alignment, must
agree to 1e-13 relative to max|y|. NOT MATLAB output.
"""
import hashlib, json, os, platform, shutil, math
import numpy as np
import mpmath as mp
import scipy
from scipy import signal

mp.mp.dps = 50
SEED = 20261215
rng = np.random.default_rng(SEED)
OP, VER = "signal.rate.resample", "0.4.0"
ENV = {"engine": "mpmath 50 digits (sinc, besseli, exact upfirdn sums); scipy.signal.upfirdn as V-11 cross-check",
       "mpmath": mp.__version__, "numpy": np.__version__, "scipy": scipy.__version__, "python": platform.python_version(), "seed": SEED,
       "note": "NOT MATLAB output; MATLAB's resample algorithm (firls × kaiser, upfirdn, delay compensation) reimplemented"}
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


def enc(x):
    x = np.asarray(x)
    if np.iscomplexobj(x):
        return {"dtype": "c128", "shape": list(x.shape), "data": [[float(z.real), float(z.imag)] for z in x.ravel()]}
    return {"dtype": "f64", "shape": list(x.shape), "data": [float(v) for v in x.ravel()]}


def mp_filter(p, q, n, beta):
    P = max(p, q)
    half = n * P
    L = 2 * half + 1
    den = mp.besseli(0, beta)
    h = []
    for k in range(L):
        r = mp.mpf(2 * k) / (L - 1) - 1
        w = mp.besseli(0, beta * mp.sqrt(max(1 - r * r, 0))) / den
        t = mp.mpf(k - half) / P
        sinc = mp.mpf(1) if t == 0 else mp.sin(mp.pi * t) / (mp.pi * t)
        h.append(sinc / P * w)
    s = mp.fsum(h)
    return [p * v / s for v in h]


def truth(x, p, q, n, beta):
    g = math.gcd(p, q); p, q = p // g, q // g
    x = np.atleast_2d(np.asarray(x))
    lx = x.shape[1]
    ly = -(-lx * p // q)
    if p == 1 and q == 1:
        return x.copy(), [mp.mpf(1)], 0, 0, p, q, ly
    h = mp_filter(p, q, n, beta)
    L = len(h)
    lhalf = (L - 1) // 2
    nz = q - lhalf % q
    delay = (lhalf + nz) // q
    hp = [mp.mpf(0)] * nz + h
    out = np.zeros((x.shape[0], ly), dtype=complex if np.iscomplexobj(x) else float)
    for c in range(x.shape[0]):
        xr = [mp.mpc(complex(v)) if np.iscomplexobj(x) else mp.mpf(float(v)) for v in x[c]]
        for m in range(ly):
            t = (m + delay) * q
            acc = []
            for i in range(lx):
                k = t - i * p
                if 0 <= k < len(hp):
                    acc.append(xr[i] * hp[k])
            v = mp.fsum(acc) if acc else mp.mpf(0)
            out[c, m] = complex(v) if np.iscomplexobj(x) else float(v)
    # V-11: scipy upfirdn with the f64 filter, MATLAB alignment
    hf = np.array([float(v) for v in hp])
    for c in range(x.shape[0]):
        full = signal.upfirdn(hf, x[c], p, q)
        ref = np.zeros(ly, dtype=full.dtype)
        seg = full[delay:delay + ly]
        ref[:len(seg)] = seg
        assert np.max(np.abs(ref - out[c])) <= 1e-13 * max(np.max(np.abs(out[c])), 1e-300), (c, np.max(np.abs(ref - out[c])))
    return out, h, nz, delay, p, q, ly


def case(family, x, p, q, n=None, beta=None, fs=None):
    x = np.asarray(x)
    req = {"x": enc(x), "p": p, "q": q}
    if n is not None: req["n"] = n
    if beta is not None: req["beta"] = beta
    if fs is not None: req["sample_rate_hz"] = fs
    y, h, nz, delay, pr, qr, ly = truth(x, p, q, n or 10, 5.0 if beta is None else beta)
    if x.ndim == 1: y = y[0]
    yv = [[float(z.real), float(z.imag)] for z in np.ravel(y)] if np.iscomplexobj(y) else [float(v) for v in np.ravel(y)]
    exp = {"y": yv, "y_shape": list(np.shape(y)), "p": pr, "q": qr, "output_length": ly, "delay": delay, "leading_zeros": nz,
           "filter": [float(v) for v in h], "sample_rate_hz": None if fs is None else fs * pr / qr}
    save(family, req, expected=exp)


t = np.arange(60)
case("up2", rng.normal(size=30), 2, 1)
case("down3", rng.normal(size=50), 1, 3)
case("three_halves_sine", np.sin(2 * np.pi * 0.05 * t[:40]), 3, 2, fs=1000.0)
case("two_thirds", rng.normal(size=45), 2, 3)
case("reduced_ratio", rng.normal(size=20), 6, 4)
case("identity", rng.normal(size=7), 5, 5)
case("short_n_rect", rng.normal(size=25), 3, 4, n=5, beta=0.0)
case("beta_high", rng.normal(size=25), 4, 3, beta=12.0)
case("multichannel", rng.normal(size=(3, 25)), 5, 4)
case("complex", rng.normal(size=20) + 1j * rng.normal(size=20), 3, 2)
case("very_short", [1.0, -2.0, 0.5], 3, 2)
case("audio_like", rng.normal(size=120), 160, 147, n=3)
case("q_multiple_of_half", rng.normal(size=16), 1, 2, n=2)   # L_half = 4 is a multiple of q: MATLAB pads q zeros
# errors
save("err_p_zero", {"x": enc(np.ones(4)), "p": 0, "q": 1}, expected_error="E.VALIDATION.SCHEMA")
save("err_p_fraction", {"x": enc(np.ones(4)), "p": 1.5, "q": 1}, expected_error="E.VALIDATION.SCHEMA")
save("err_n_zero", {"x": enc(np.ones(4)), "p": 2, "q": 1, "n": 0}, expected_error="E.VALIDATION.SCHEMA")
save("err_missing_q", {"x": enc(np.ones(4)), "p": 2}, expected_error="E.VALIDATION.SCHEMA")
save("err_nan", {"x": {"dtype": "f64", "shape": [3], "data": [1.0, "NaN", 2.0]}, "p": 2, "q": 1}, expected_error="E.VALIDATION.NON_FINITE")
save("err_3d", {"x": {"dtype": "f64", "shape": [1, 2, 2], "data": [1.0, 2.0, 3.0, 4.0]}, "p": 2, "q": 1}, expected_error="E.VALIDATION.SHAPE")
print(f"{OP}: {count} cases")
