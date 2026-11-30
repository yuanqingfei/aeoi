"""Golden cases for signal.filter.filtfilt and signal.design.freqz (spec v0.4.32, 10.50, 10.51).

filtfilt — truth: the algorithm of FF-1 – FF-3 (odd extension of nfact samples, closed-form steady-state zi scaled
by the first sample, transposed direct form II forward and backward; sos section by section, each with its own zi
scaled by the first sample of its input) carried out in mpmath at 40 digits on the stored data. scipy.signal.filtfilt
(padtype = odd, padlen = nfact, same zi convention) is recorded for comparison only (b/a cases).
freqz — truth: B(e^{jω})/A(e^{jω}) in mpmath at 40 digits at the f64 frequencies the operator computes
(ω_k = (span·k)/n in f64; explicit Hz: 2π·f/fs in f64). Warnings are predicted from the truth: the polynomial
condition numbers Σ|c_i|/|P(e^{jω})| at each point, only clear cases written.
Filter coefficients come from scipy.signal.butter (inputs only). NOT MATLAB output. Store: golden/mpmath/<op>/0.4.0.
"""
import hashlib, json, math, os, platform, shutil
import numpy as np
import mpmath as mp
import scipy
from scipy import signal as sg

mp.mp.dps = 40
SEED = 20261201
rng = np.random.default_rng(SEED)
U = 2.0 ** -53
VER = "0.4.0"
ENV = {"engine": "mpmath", "mpmath": mp.__version__, "dps": 40, "numpy": np.__version__, "scipy": scipy.__version__, "python": platform.python_version(), "seed": SEED,
       "method": "filtfilt: FF-1 – FF-3 at 40 digits; freqz: B/A at the f64 frequency points at 40 digits", "note": "high-precision truth; NOT MATLAB output"}


def canon(o):
    return json.dumps(o, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def enc(x):
    x = np.asarray(x, float)
    return {"dtype": "f64", "shape": list(x.shape), "data": [float(v) for v in x.ravel()]}


class Saver:
    def __init__(self, op):
        self.op, self.count = op, 0
        self.dir = f"golden/mpmath/{op}/{VER}"
        shutil.rmtree(self.dir, ignore_errors=True); os.makedirs(self.dir)

    def save(self, family, request, expected=None, expected_error=None, expect_warning=None):
        case = {"spec": "aeoi/0.4", "operator": self.op, "operator_version": VER, "case_family": family, "request": request, "reference_env": ENV}
        if expected is not None: case["expected"] = expected
        if expected_error is not None: case["expected_error"] = expected_error
        if expect_warning: case["expect_warning"] = expect_warning
        h = hashlib.sha256(canon(case).encode()).hexdigest()[:12]
        json.dump(case, open(f"{self.dir}/{family}_{h}.json", "w"), indent=1, ensure_ascii=False, allow_nan=False)
        self.count += 1


# ============================================================================================= filtfilt
FF = Saver("signal.filter.filtfilt")


def mp_lfilter(b, a, x, zi):
    m = max(len(b), len(a))
    bn = [mp.mpf(float(b[i])) / mp.mpf(float(a[0])) if i < len(b) else mp.mpf(0) for i in range(m)]
    an = [mp.mpf(float(a[i])) / mp.mpf(float(a[0])) if i < len(a) else mp.mpf(0) for i in range(m)]
    z = list(zi) + [mp.mpf(0)]
    y = []
    for xv in x:
        yn = bn[0] * xv + z[0]
        for i in range(m - 1):
            z[i] = bn[i + 1] * xv + z[i + 1] - an[i + 1] * yn
        y.append(yn)
    return y


def mp_zi(b, a):
    m = max(len(b), len(a))
    bn = [mp.mpf(float(b[i])) / mp.mpf(float(a[0])) if i < len(b) else mp.mpf(0) for i in range(m)]
    an = [mp.mpf(float(a[i])) / mp.mpf(float(a[0])) if i < len(a) else mp.mpf(0) for i in range(m)]
    g = mp.fsum(bn) / mp.fsum(an)
    z = [mp.mpf(0)] * (m - 1)
    for i in reversed(range(m - 1)):
        z[i] = bn[i + 1] - an[i + 1] * g + (z[i + 1] if i + 1 < m - 1 else 0)
    return z


def mp_filtfilt(x, b=None, a=None, sos=None):
    x = [mp.mpf(float(v)) for v in x]
    nfact = 6 * len(sos) if sos is not None else max(1, 3 * (max(len(b), len(a)) - 1))
    n = len(x)
    ext = [2 * x[0] - x[k] for k in range(nfact, 0, -1)] + x + [2 * x[-1] - x[n - 1 - k] for k in range(1, nfact + 1)]
    sections = [(s[:3], s[3:]) for s in sos] if sos is not None else [(b, a)]
    cur = ext
    for p in range(2):
        for bb, aa in sections:
            zi = mp_zi(bb, aa)
            cur = mp_lfilter(bb, aa, cur, [v * cur[0] for v in zi])
        cur = cur[::-1]
    return [float(v) for v in cur[nfact:nfact + n]], nfact


def ff_case(fam, x, b=None, a=None, sos=None, warn=None):
    x = np.asarray(x, float)
    rows = x if x.ndim == 2 else x[None, :]
    ys = []; nfact = None; sc = []
    for r in rows:
        y, nfact = mp_filtfilt(r, b, a, sos)
        ys.append(y)
        if sos is None:
            sc.append(float(np.max(np.abs(sg.filtfilt(b, a, r, padtype="odd", padlen=nfact) - np.array(y)))))
    req = {"x": enc(x)}
    if sos is not None: req["sos"] = enc(sos)
    else: req["b"] = [float(v) for v in b]; req["a"] = [float(v) for v in a]
    # sensitivity scale: ℓ1 norm of the impulse response (rounding errors of a recursion are amplified by it)
    imp = np.zeros(2000); imp[0] = 1.0
    h = sg.sosfilt(sos, imp) if sos is not None else sg.lfilter(b, a, imp)
    exp = {"y_true": [v for y in ys for v in y], "shape": list(x.shape), "pad_length": nfact, "form": "sos" if sos is not None else "ba",
           "l1_impulse": float(np.sum(np.abs(h))), "scipy_max_abs_diff": max(sc) if sc else None}
    FF.save(fam, req, exp, expect_warning=warn)


t = np.arange(200)
noisy = np.sin(2 * np.pi * t / 40) + 0.3 * rng.normal(size=200)
b4, a4 = sg.butter(4, 0.2)
ff_case("butter4_lowpass_ba", noisy, b4, a4)
sos8 = sg.butter(8, 0.1, output="sos")
ff_case("butter8_lowpass_sos", np.concatenate([noisy, noisy[::-1], noisy]), sos=sos8)
b3h, a3h = sg.butter(3, 0.3, btype="high")
ff_case("butter3_highpass_ba", noisy, b3h, a3h)
ff_case("fir_moving_average", rng.normal(size=60), [1 / 3, 1 / 3, 1 / 3], [1.0])
b2, a2 = sg.butter(2, 0.25)
ff_case("multichannel", np.vstack([noisy[:100], 2.0 + noisy[100:]]), b2, a2)
ff_case("step_edges", np.concatenate([np.zeros(25), np.ones(25)]), b2, a2)
ff_case("minimum_length", rng.normal(size=7), b2, a2)
ff_case("unstable_warns", rng.normal(size=30), [1.0], [1.0, -1.05], warn="W.DOMAIN.UNSTABLE_SYSTEM")
FF.save("too_short", {"x": enc(rng.normal(size=6)), "b": [float(v) for v in b2], "a": [float(v) for v in a2]}, expected_error="E.VALIDATION.SHAPE")
FF.save("integrator_no_steady_state", {"x": enc(np.ones(10)), "b": [1.0], "a": [1.0, -1.0]}, expected_error="E.DOMAIN.NO_STEADY_STATE")
# FF-2 (v0.4.35, PY-82): |Σa| = 2.8e-17 exactly (0 left to right) is far below 4·m·u·Σ|a| = 3.6e-15
_a = [1.0, -0.1, -0.2, -0.7]
assert abs(math.fsum(_a)) < 0.25 * 4 * 4 * 2.0 ** -53 * sum(abs(v) for v in _a)
FF.save("pole_indistinguishable_from_one", {"x": enc(np.ones(10)), "b": [1.0], "a": _a}, expected_error="E.DOMAIN.NO_STEADY_STATE")
FF.save("both_forms", {"x": enc(np.ones(30)), "b": [1.0], "a": [1.0], "sos": enc([[1.0, 0, 0, 1.0, 0, 0]])}, expected_error="E.VALIDATION.OPTION_CONFLICT")
FF.save("a0_zero", {"x": enc(np.ones(30)), "b": [1.0], "a": [0.0, 1.0]}, expected_error="E.VALIDATION.ZERO_DENOMINATOR")
FF.save("sos_bad_shape", {"x": enc(np.ones(30)), "sos": enc([[1.0, 0, 0, 1.0, 0]])}, expected_error="E.VALIDATION.SHAPE")
FF.save("missing_x", {"b": [1.0], "a": [1.0]}, expected_error="E.VALIDATION.SCHEMA")
print("filtfilt golden:", FF.count)

# ================================================================================================ freqz
FZ = Saver("signal.design.freqz")


def mp_poly(c, z):
    return mp.fsum(mp.mpf(float(ci)) * z ** (-i) for i, ci in enumerate(c))


def fz_case(fam, b=None, a=None, sos=None, n=None, whole=None, fs=None, w=None, warn=None):
    if w is not None:
        wr = [2.0 * math.pi * v / fs for v in w] if fs else list(map(float, w))
    else:
        nn = 512 if n is None else n
        span = 2.0 * math.pi if whole else math.pi
        wr = [span * k / nn for k in range(nn)]
    hs, cn, cd = [], [], []
    for wk in wr:
        z = mp.expj(mp.mpf(wk))
        secs = [(s[:3], s[3:]) for s in sos] if sos is not None else [(b, a if a is not None else [1.0])]
        hv = mp.mpc(1); c1 = 0; c2 = 0
        for bb, aa in secs:
            m = max(len(bb), len(aa))
            B = mp_poly(bb, z); A = mp_poly(aa, z)
            hv *= B / A
            c1 += (2 * m) * U * sum(abs(float(v)) for v in bb) / max(float(abs(B)), 1e-300)
            c2 += (2 * m) * U * sum(abs(float(v)) for v in aa) / float(abs(A))
        hs.append(hv); cn.append(c1); cd.append(c2)
    req = {}
    if sos is not None: req["sos"] = enc(sos)
    else:
        req["b"] = [float(v) for v in b]
        if a is not None: req["a"] = [float(v) for v in a]
    for key, v in (("n", n), ("whole", whole), ("fs", fs), ("w", w)):
        if v is not None: req[key] = v
    # predicted warnings: clear cases only
    # NEAR_POLE: denominator bound > 1e-6; ZERO_ON_GRID: numerator bound ≥ 1/2 (FZ-4)
    assert all(v < 1e-8 or v > 1e-4 for v in cd), f"{fam}: a denominator bound is too close to 1e-6"
    assert all(v < 0.05 or v > 5 for v in cn), f"{fam}: a numerator bound is too close to 1/2"
    want = []
    if max(cd) > 1e-4: want.append("W.NUMERICAL.NEAR_POLE")
    if max(cn) > 5: want.append("W.NUMERICAL.ZERO_ON_GRID")
    assert (warn or []) == want, (fam, want)
    exp = {"h_true": [[float(v.real), float(v.imag)] for v in hs], "w_true": wr, "f_true": [v * fs / (2.0 * math.pi) for v in wr] if fs else None,
           "cond_num": cn, "cond_den": cd}
    FZ.save(fam, req, exp, expect_warning=want[0] if len(want) == 1 else (want or None))


fz_case("butter4_ba_default", b4, a4)
sos10 = sg.butter(10, 0.25, output="sos")
fz_case("butter10_sos", sos=sos10, n=256)
fz_case("fir_whole", [0.25, 0.5, 0.25, 0.1], n=8, whole=True)
fz_case("fs_hz", b2, a2, n=100, fs=1000.0)
fz_case("explicit_w_hz", b2, a2, fs=48000.0, w=[0.0, 100.0, 1000.0, 6000.0, 20000.0])
fz_case("explicit_w_rad", b3h, a3h, w=[0.1, 0.5, 1.0, 2.0, 3.0])
fz_case("zero_on_grid", [1.0, 1.0], n=4, whole=True, warn=["W.NUMERICAL.ZERO_ON_GRID"])
r = 1 - 1e-13
fz_case("near_pole", [1.0], [1.0, 0.0, r * r], n=8, warn=["W.NUMERICAL.NEAR_POLE"])
FZ.save("pole_on_grid", {"b": [1.0], "a": [1.0, -1.0]}, expected_error="E.NUMERICAL.POLE_ON_GRID")
FZ.save("w_with_n", {"b": [1.0], "w": [0.1], "n": 8}, expected_error="E.VALIDATION.OPTION_CONFLICT")
FZ.save("both_forms", {"b": [1.0], "a": [1.0], "sos": enc([[1.0, 0, 0, 1.0, 0, 0]])}, expected_error="E.VALIDATION.OPTION_CONFLICT")
FZ.save("n_zero", {"b": [1.0], "n": 0}, expected_error="E.VALIDATION.SCHEMA")
FZ.save("fs_negative", {"b": [1.0], "fs": -1.0}, expected_error="E.VALIDATION.SCHEMA")
FZ.save("a0_zero", {"b": [1.0], "a": [0.0, 1.0]}, expected_error="E.VALIDATION.ZERO_DENOMINATOR")
print("freqz golden:", FZ.count)

# ============================================================================================= examples
ex = {"signal.filter.filtfilt": {"request.json": {"x": enc(noisy[:100]), "b": [float(v) for v in b2], "a": [float(v) for v in a2]},
                                 "request.sos.json": {"x": enc(noisy), "sos": enc(sos8)},
                                 "request.error.json": {"x": enc(np.ones(10)), "b": [1.0], "a": [1.0, -1.0]}},
      "signal.design.freqz": {"request.json": {"b": [float(v) for v in b4], "a": [float(v) for v in a4], "n": 8},
                              "request.zero.json": {"b": [1.0, 1.0], "n": 4, "whole": True},
                              "request.error.json": {"b": [1.0], "a": [1.0, -1.0]}}}
for op, reqs in ex.items():
    os.makedirs(f"examples/{op}", exist_ok=True)
    for name, req in reqs.items():
        open(f"examples/{op}/{name}", "w").write(json.dumps(req, indent=2, ensure_ascii=False) + "\n")
print("examples written")
