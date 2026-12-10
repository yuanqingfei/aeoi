#!/usr/bin/env python3
"""Golden cases for signal.spectral.spectrogram and signal.spectral.hilbert (spec v0.4.45, 10.70–10.71).

Truth: closed-form windows and direct DFTs at 40 mpmath digits on the stored f64 data
(spectrogram: per-segment periodograms exactly as pwelch PW-3 without averaging; hilbert: DFT, the h sequence,
inverse DFT / N, then |z|, the BD-6 unwrap in radians and the instantaneous frequency in mpmath).
Cross-checks only (V-11): scipy.signal.spectrogram (detrend=False, mode="psd") and scipy.signal.hilbert.
NOT MATLAB output. Golden store: golden/mpmath/<op>/0.4.0 (V-3).
"""
import hashlib, json, math, os, platform, shutil

import numpy as np
import mpmath as mp
import scipy
import scipy.signal as ss

mp.mp.dps = 40
os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
SEED = 20261210
rng = np.random.default_rng(SEED)
VER = "0.4.0"
ENV = {"engine": "mpmath", "mpmath": mp.__version__, "dps": 40, "numpy": np.__version__, "scipy": scipy.__version__,
       "python": platform.python_version(), "seed": SEED,
       "method": "closed-form windows + direct DFT at 40 digits (spectrogram: PW-3 per segment; hilbert: HB-3 h sequence, inverse DFT / N, BD-6 unwrap in radians); scipy is a V-11 cross-check only",
       "note": "high-precision truth; NOT MATLAB output"}


def canon(o):
    return json.dumps(o, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


class Saver:
    def __init__(self, op):
        self.op, self.count, self.ok, self.err = op, 0, 0, 0
        self.dir = f"golden/mpmath/{op}/{VER}"
        shutil.rmtree(self.dir, ignore_errors=True)
        os.makedirs(self.dir)

    def save(self, family, request, expected=None, expected_error=None):
        case = {"spec": "aeoi/0.4", "operator": self.op, "operator_version": VER, "case_family": family,
                "request": request, "reference_env": ENV}
        if expected is not None:
            case["expected"] = expected
        if expected_error is not None:
            case["expected_error"] = expected_error
        h = hashlib.sha256(canon(case).encode()).hexdigest()[:12]
        json.dump(case, open(f"{self.dir}/{family}_{h}.json", "w"), indent=1, ensure_ascii=False, allow_nan=False)
        self.count += 1
        self.err += expected_error is not None
        self.ok += expected_error is None


def mat(x):
    return {"dtype": "f64", "shape": [len(x)], "data": [float(v) for v in x]}


def f_window(kind, x):
    t = 2 * mp.pi * x
    return {"hamming": lambda: mp.mpf("0.54") - mp.mpf("0.46") * mp.cos(t),
            "hann": lambda: mp.mpf("0.5") - mp.mpf("0.5") * mp.cos(t),
            "rectangular": lambda: mp.mpf(1)}[kind]()


def mp_window(kind, n, periodic):
    if n == 1:
        return [mp.mpf(1)]
    m = n + 1 if periodic else n
    w = [f_window(kind, mp.mpf(k) / (m - 1)) for k in range(m)]
    return w[:n] if periodic else w


def dft(xw, inverse=False):
    n = len(xw)
    sg = 1 if inverse else -1
    out = []
    for k in range(n):
        re = im = mp.mpf(0)
        for j, (a, b) in enumerate(xw):
            ang = sg * 2 * mp.pi * ((k * j) % n) / n
            c, s = mp.cos(ang), mp.sin(ang)
            re += a * c - b * s
            im += a * s + b * c
        out.append((re, im))
    return out


def frequencies(nfft, one_sided, fs):
    n_out = nfft // 2 + 1 if one_sided else nfft
    return [(k if (one_sided or k < math.ceil(nfft / 2)) else k - nfft) * fs / nfft for k in range(n_out)]


# ============================================================================================ spectrogram
def spectro_truth(x, L, noverlap, nfft, kind="hamming", periodic=True, density=True, fs=None):
    seq = [mp.mpf(float(v)) for v in x]
    n = len(seq)
    w = mp_window(kind, L, periodic)
    hop = L - noverlap
    T = 1 + (n - L) // hop
    f = 1.0 if fs is None else fs
    denom = mp.mpf(f) * sum(v * v for v in w) if density else sum(w) ** 2
    K = nfft // 2 + 1
    S = [[None] * T for _ in range(K)]
    P = [[None] * T for _ in range(K)]
    for s in range(T):
        xw = [(seq[s * hop + k] * w[k], mp.mpf(0)) if k < L else (mp.mpf(0), mp.mpf(0)) for k in range(nfft)]
        X = dft(xw)
        for k in range(K):
            S[k][s] = (float(X[k][0]), float(X[k][1]))
            p = (X[k][0] ** 2 + X[k][1] ** 2) / denom
            if k != 0 and not (nfft % 2 == 0 and k == nfft // 2):
                p *= 2
            P[k][s] = float(p)
    t = [((s * hop) + L / 2) / f for s in range(T)]
    return S, P, frequencies(nfft, True, f), t, T


def spectrogram_cases():
    sv = Saver("signal.spectral.spectrogram")

    def add(family, x, L=None, noverlap=None, nfft=None, fs=None, kind="hamming", periodic=True, scaling=None, req_extra=None):
        req = {"x": mat(x)}
        n = len(x)
        if kind != "hamming":
            req["window"] = kind          # named window, default segment length
        elif L is not None:
            req["window"] = L             # segment length, default Hamming
        if noverlap is not None:
            req["noverlap"] = noverlap
        if nfft is not None:
            req["nfft"] = nfft
        if fs is not None:
            req["sample_rate_hz"] = fs
        if scaling:
            req["scaling"] = scaling
        if req_extra:
            req.update(req_extra)
        LL = L if (isinstance(L, int) and kind == "hamming") else ((2 * n) // 9 or n)
        no = LL // 2 if noverlap is None else noverlap
        nf = nfft if nfft is not None else max(256, 1 << (LL - 1).bit_length() if LL > 1 else 1)
        density = scaling != "spectrum"
        S, P, f, t, T = spectro_truth(x, LL, no, nf, kind, periodic, density, fs)
        # V-11: scipy agrees on P and t (window must be the same periodic window; no detrend)
        win = ss.get_window(kind if kind != "rectangular" else "boxcar", LL, fftbins=periodic)
        sf, st, sp = ss.spectrogram(np.array(x, float), fs=1.0 if fs is None else fs, window=win, nperseg=LL, noverlap=no, nfft=nf,
                                    detrend=False, return_onesided=True, scaling="density" if density else "spectrum", mode="psd")
        assert np.allclose(sp, np.array(P), rtol=1e-9, atol=1e-12 * np.max(np.abs(P))), family
        assert np.allclose(st, t, rtol=0, atol=1e-12), (family, st, t)
        K = len(f)
        exp = {"s": {"dtype": "c128", "shape": [K, T], "data": [list(S[k][s]) for k in range(K) for s in range(T)]},
               "p": {"dtype": "f64", "shape": [K, T], "data": [P[k][s] for k in range(K) for s in range(T)]},
               "frequency": f, "time": t, "segment_length": LL, "noverlap": no, "nfft": nf, "n_segments": T}
        sv.save(family, req, expected=exp)

    fs = 100.0
    tt = np.arange(300) / fs
    chirp = np.cos(2 * np.pi * (5 * tt + 10 * tt ** 2))
    add("chirp_defaults_fs", chirp, fs=fs)
    add("chirp_explicit", chirp, L=40, noverlap=30, nfft=64, fs=fs)
    add("tone_no_fs", np.sin(0.4 * np.arange(120)), L=32, noverlap=16, nfft=32)
    add("odd_nfft_spectrum", rng.normal(size=90), L=21, noverlap=7, nfft=25, scaling="spectrum")
    add("no_overlap", rng.normal(size=64), L=16, noverlap=0, nfft=16)
    add("hann_named", np.cos(0.9 * np.arange(200)), L=None, kind="hann")
    add("short_record", [1.0, -2.0, 0.5, 3.0])
    # errors
    sv.save("matrix_input", {"x": {"dtype": "f64", "shape": [2, 8], "data": [0.0] * 16}}, expected_error="E.VALIDATION.SHAPE")
    sv.save("noverlap_eq_L", {"x": mat(range(16)), "window": 8, "noverlap": 8}, expected_error="E.VALIDATION.RANGE")
    sv.save("nfft_shorter", {"x": mat([0.0] * 64), "window": 32, "nfft": 16}, expected_error="E.VALIDATION.RANGE")
    sv.save("complex_onesided", {"x": {"dtype": "c128", "shape": [8], "data": [[float(j), 0.0] for j in range(8)]}, "sides": "one"}, expected_error="E.VALIDATION.OPTION_CONFLICT")
    sv.save("nan_input", {"x": {"dtype": "f64", "shape": [3], "data": [1.0, "NaN", 2.0]}}, expected_error="E.VALIDATION.NON_FINITE")
    print(f"spectrogram: {sv.count} ({sv.ok} ok, {sv.err} err)")


# ============================================================================================ hilbert
def wrap_rad(p):
    return p - 2 * mp.pi * mp.ceil((p - mp.pi) / (2 * mp.pi))


def hilbert_truth(x, N, fs):
    seq = [(mp.mpf(float(x[k])) if k < len(x) else mp.mpf(0), mp.mpf(0)) for k in range(N)]
    X = dft(seq)
    half = (N + 1) // 2
    Y = []
    for k, (a, b) in enumerate(X):
        if k == 0 or (N % 2 == 0 and k == N // 2):
            Y.append((a, b))
        elif k < half:
            Y.append((2 * a, 2 * b))
        else:
            Y.append((mp.mpf(0), mp.mpf(0)))
    Z = [(a / N, b / N) for a, b in dft(Y, inverse=True)]
    env = [mp.sqrt(a * a + b * b) for a, b in Z]
    ph, prev = [], None
    for a, b in Z:
        if a == 0 and b == 0:
            ph.append(None)
            continue
        ang = mp.atan2(b, a)
        cur = wrap_rad(ang) if prev is None else prev[1] + wrap_rad(ang - prev[0])
        ph.append(cur)
        prev = (ang, cur)
    inst = None
    if fs is not None:
        inst = [float((ph[k + 1] - ph[k]) / (2 * mp.pi) * fs) for k in range(N - 1)]
    return Z, env, ph, inst


def hilbert_cases():
    sv = Saver("signal.spectral.hilbert")

    def add(family, x, n=None, fs=None):
        req = {"x": mat(x)}
        if n is not None:
            req["n"] = n
        if fs is not None:
            req["sample_rate_hz"] = fs
        N = len(x) if n is None else n
        Z, env, ph, inst = hilbert_truth(x, N, fs)
        xr = np.zeros(N)
        xr[:min(N, len(x))] = np.array(x, float)[:N]
        sz = ss.hilbert(xr)   # V-11: same h sequence (Marple 1999)
        assert np.allclose(sz, [complex(float(a), float(b)) for a, b in Z], rtol=0, atol=1e-12 * max(1.0, np.max(np.abs(xr)))), family
        exp = {"z": {"dtype": "c128", "shape": [N], "data": [[float(a), float(b)] for a, b in Z]},
               "envelope": [float(v) for v in env], "phase": [float(v) for v in ph],
               "inst_frequency": inst, "n": N}
        sv.save(family, req, expected=exp)

    fs = 1000.0
    t = np.arange(256) / fs
    am = (1 + 0.5 * np.cos(2 * np.pi * 8 * t)) * np.cos(2 * np.pi * 120 * t)
    add("am_signal_fs", am, fs=fs)
    add("cosine_exact_bins", np.cos(2 * np.pi * 5 * np.arange(64) / 64), fs=64.0)
    add("odd_length", np.sin(0.37 * np.arange(51)))
    add("chirp", np.cos(2 * np.pi * (20 * t[:200] + 300 * t[:200] ** 2)), fs=fs)
    add("padded_n", rng.normal(size=40), n=64)
    add("truncated_n", rng.normal(size=40), n=25)
    add("single_sample", [2.5])
    add("two_samples", [1.0, -3.0])
    sv.save("complex_input", {"x": {"dtype": "c128", "shape": [2], "data": [[1.0, 0.0], [0.0, 1.0]]}}, expected_error="E.VALIDATION.DTYPE")
    sv.save("nan_input", {"x": {"dtype": "f64", "shape": [2], "data": [1.0, "NaN"]}}, expected_error="E.VALIDATION.NON_FINITE")
    sv.save("three_d", {"x": {"dtype": "f64", "shape": [1, 1, 2], "data": [1.0, 2.0]}}, expected_error="E.VALIDATION.SHAPE")
    sv.save("n_zero", {"x": mat([1.0, 2.0]), "n": 0}, expected_error="E.VALIDATION.SCHEMA")
    print(f"hilbert: {sv.count} ({sv.ok} ok, {sv.err} err)")


if __name__ == "__main__":
    spectrogram_cases()
    hilbert_cases()
