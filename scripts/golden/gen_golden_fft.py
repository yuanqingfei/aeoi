"""Golden cases for signal.spectral.fft (spec v0.4.7, 10.17).

Engines: numpy.fft (pocketfft; fft/ifft with norm=..., rfft for sides = one, fftfreq/rfftfreq) for every case,
and mpmath (50-digit direct DFT, the exact answer) for small lengths. NOT MATLAB output (MATLAB fft/ifft use the
same definition as normalization = backward).
"""
import base64, hashlib, json, os, platform, shutil
import numpy as np
import mpmath as mp

SEED = 20261124
rng = np.random.default_rng(SEED)
OP, VER = "signal.spectral.fft", "0.4.0"
ENV_NP = {"engine": "numpy.fft (pocketfft)", "numpy": np.__version__, "python": platform.python_version(), "seed": SEED, "note": "NOT MATLAB output"}
ENV_MP = {"engine": "mpmath direct DFT, 50 digits", "mpmath": mp.__version__, "python": platform.python_version(), "seed": SEED, "note": "exact reference (rounded to f64); NOT MATLAB output"}
DIRS = {e: f"golden/{e}/{OP}/{VER}" for e in ("python-control", "mpmath")}
for d in DIRS.values():
    shutil.rmtree(d, ignore_errors=True); os.makedirs(d)


def canon(o):
    return json.dumps(o, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


count = {"python-control": 0, "mpmath": 0}
def save(engine, family, request, expected=None, expected_error=None):
    case = {"spec": "aeoi/0.4", "operator": OP, "operator_version": VER, "case_family": family, "request": request,
            "reference_env": ENV_MP if engine == "mpmath" else ENV_NP}
    if expected is not None: case["expected"] = expected
    if expected_error is not None: case["expected_error"] = expected_error
    h = hashlib.sha256(canon(case).encode()).hexdigest()[:12]
    json.dump(case, open(f"{DIRS[engine]}/{family}_{h}.json", "w"), indent=1, ensure_ascii=False)
    count[engine] += 1


def enc(x):
    x = np.asarray(x)
    if np.iscomplexobj(x):
        return {"dtype": "c128", "shape": list(x.shape), "data": [[float(z.real), float(z.imag)] for z in x.ravel()]}
    return {"dtype": "f64", "shape": list(x.shape), "data": [float(v) for v in x.ravel()]}


def b64(x):
    a = np.ascontiguousarray(np.asarray(x, "<f8")); raw = a.tobytes()
    return {"dtype": "f64", "shape": list(a.shape), "order": "C", "byte_order": "little",
            "data_b64": base64.b64encode(raw).decode(), "sha256": "sha256:" + hashlib.sha256(raw).hexdigest()}


def ref_numpy(x, n=None, direction="forward", norm="backward", sides="two", fs=None):
    x = np.atleast_2d(np.asarray(x)) if np.ndim(x) == 2 else np.asarray(x)
    nn = n or x.shape[-1]
    if sides == "one":
        X = np.fft.rfft(x, n=nn, axis=-1, norm=norm)
        f = np.fft.rfftfreq(nn, d=1.0 / (fs or 1.0))
    else:
        X = (np.fft.ifft if direction == "inverse" else np.fft.fft)(x, n=nn, axis=-1, norm=norm)
        f = np.fft.fftfreq(nn, d=1.0 / (fs or 1.0))
    return X, f, nn


def expected_of(X, f, nn, x, direction, norm, sides, fs):
    X = np.asarray(X)
    return {"X": [[float(z.real), float(z.imag)] for z in X.ravel()], "shape": list(X.shape), "frequency": [float(v) for v in f],
            "frequency_unit": "Hz" if fs else "cycles/sample", "n": nn, "input_length": int(np.shape(x)[-1]),
            "direction": direction, "normalization": norm, "sides": sides}


def case(family, x, n=None, direction=None, norm=None, sides=None, fs=None, x_enc=None):
    req = {"x": x_enc if x_enc is not None else enc(x)}
    if n is not None: req["n"] = n
    if direction is not None: req["direction"] = direction
    if norm is not None: req["normalization"] = norm
    if sides is not None: req["sides"] = sides
    if fs is not None: req["sample_rate_hz"] = fs
    X, f, nn = ref_numpy(x, n, direction or "forward", norm or "backward", sides or "two", fs)
    save("python-control", family, req, expected_of(X, f, nn, x, direction or "forward", norm or "backward", sides or "two", fs))


def mp_dft(x, inverse, norm):
    mp.mp.dps = 50
    n = len(x); sgn = 1 if inverse else -1
    s = {"backward": (mp.mpf(1) / n if inverse else mp.mpf(1)), "ortho": 1 / mp.sqrt(n), "forward": (mp.mpf(1) if inverse else mp.mpf(1) / n)}[norm]
    xs = [mp.mpc(complex(v)) for v in x]
    return [s * mp.fsum(xs[j] * mp.expjpi(sgn * mp.mpf(2 * ((j * k) % n)) / n) for j in range(n)) for k in range(n)]


def case_mp(family, x, direction="forward", norm="backward"):
    req = {"x": enc(x)}
    if direction != "forward": req["direction"] = direction
    if norm != "backward": req["normalization"] = norm
    X = mp_dft(list(np.asarray(x).ravel()), direction == "inverse", norm)
    Xc = np.array([complex(z) for z in X])
    save("mpmath", family, req, expected_of(Xc, np.fft.fftfreq(len(x)), len(x), x, direction, norm, "two", None))


# ---- analytic and basic
t16 = np.arange(16)
case("single_tone", np.cos(2 * np.pi * 3 * t16 / 16), fs=16.0)
case("impulse", np.eye(1, 32, 0).ravel())                       # δ → all ones
case("constant", np.ones(10))
case("length_one", np.array([2.5]))
# ---- lengths: powers of two, odd composite, prime (Bluestein/Rader paths)
for nn in (8, 64, 1024):
    case("real_pow2", rng.normal(size=nn))
for nn in (15, 99, 360):
    case("real_composite", rng.normal(size=nn))
for nn in (97, 1009):
    case("real_prime", rng.normal(size=nn))
for nn in (128, 255):
    case("complex_random", rng.normal(size=nn) + 1j * rng.normal(size=nn))
# ---- conventions
xc = rng.normal(size=64) + 1j * rng.normal(size=64)
for norm in ("backward", "ortho", "forward"):
    case("normalization_forward", xc, norm=norm)
    case("normalization_inverse", xc, direction="inverse", norm=norm)
case("explicit_defaults", rng.normal(size=32), direction="forward", norm="backward", sides="two")
case("one_sided_even", rng.normal(size=64), sides="one", fs=1000.0)
case("one_sided_odd", rng.normal(size=63), sides="one", fs=1000.0)
case("one_sided_ortho", rng.normal(size=50), sides="one", norm="ortho")
case("sample_rate", np.sin(2 * np.pi * 50 * np.arange(200) / 1000.0), fs=1000.0)
case("zero_pad", rng.normal(size=100), n=128)
case("truncate", rng.normal(size=100), n=64)
case("multichannel", rng.normal(size=(3, 256)), fs=200.0)
case("multichannel_complex", rng.normal(size=(2, 30)) + 1j * rng.normal(size=(2, 30)), direction="inverse")
xl = rng.normal(size=8192)
case("long_b64", xl, sides="one", fs=48000.0, x_enc=b64(xl))
# ---- exact reference (mpmath)
for nn in (8, 16, 17, 31):
    case_mp("exact_real", rng.normal(size=nn))
case_mp("exact_complex", rng.normal(size=12) + 1j * rng.normal(size=12))
case_mp("exact_inverse_ortho", rng.normal(size=9) + 1j * rng.normal(size=9), direction="inverse", norm="ortho")
# ---- errors
save("python-control", "complex_one_sided", {"x": enc(xc[:8]), "sides": "one"}, expected_error="E.VALIDATION.OPTION_CONFLICT")
save("python-control", "inverse_one_sided", {"x": enc(np.ones(8)), "sides": "one", "direction": "inverse"}, expected_error="E.VALIDATION.OPTION_CONFLICT")
save("python-control", "three_d", {"x": {"dtype": "f64", "shape": [2, 2, 2], "data": [1.0] * 8}}, expected_error="E.VALIDATION.SHAPE")
save("python-control", "bool_dtype", {"x": {"dtype": "bool", "shape": [3], "data": [True, False, True]}}, expected_error="E.VALIDATION.DTYPE")
save("python-control", "nonfinite", {"x": {"dtype": "f64", "shape": [3], "data": [1.0, "NaN", 2.0]}}, expected_error="E.VALIDATION.NON_FINITE")
save("python-control", "n_zero", {"x": enc(np.ones(4)), "n": 0}, expected_error="E.VALIDATION.SCHEMA")
save("python-control", "missing_x", {"n": 4}, expected_error="E.VALIDATION.SCHEMA")
save("python-control", "bad_normalization", {"x": enc(np.ones(4)), "normalization": "unitary"}, expected_error="E.VALIDATION.SCHEMA")

# ---- v0.4.53: 2-D transform (fft2 / ifft2, dimension = 2, FT-7)
rng2 = np.random.default_rng(20261214)


def ref_numpy2(x, n2=None, direction="forward", norm="backward", fs=None):
    x = np.asarray(x)
    s = tuple(n2) if n2 is not None else x.shape
    X = (np.fft.ifft2 if direction == "inverse" else np.fft.fft2)(x, s=s, norm=norm)
    fc = np.fft.fftfreq(s[1], d=1.0 / (fs or 1.0))
    fr = np.fft.fftfreq(s[0], d=1.0 / (fs or 1.0))
    return X, fc, fr, list(s)


def expected_of2(X, fc, fr, s, x, direction, norm, fs):
    X = np.asarray(X)
    return {"X": [[float(z.real), float(z.imag)] for z in X.ravel()], "shape": list(X.shape),
            "frequency": [float(v) for v in fc], "frequency_row": [float(v) for v in fr],
            "frequency_unit": "Hz" if fs else "cycles/sample",
            "n": int(s[1]), "n2": [int(s[0]), int(s[1])], "dimension": 2,
            "input_length": int(np.shape(x)[1]), "input_shape": [int(np.shape(x)[0]), int(np.shape(x)[1])],
            "direction": direction, "normalization": norm, "sides": "two"}


def case2(family, x, n2=None, direction=None, norm=None, fs=None):
    req = {"x": enc(x), "dimension": 2}
    if n2 is not None: req["n2"] = list(n2)
    if direction is not None: req["direction"] = direction
    if norm is not None: req["normalization"] = norm
    if fs is not None: req["sample_rate_hz"] = fs
    X, fc, fr, s = ref_numpy2(x, n2, direction or "forward", norm or "backward", fs)
    save("python-control", family, req, expected_of2(X, fc, fr, s, x, direction or "forward", norm or "backward", fs))


def mp_dft2(x, inverse, norm):
    mp.mp.dps = 50
    x = np.asarray(x)
    m, n = x.shape
    sgn = 1 if inverse else -1
    sc = lambda L: {"backward": (mp.mpf(1) / L if inverse else mp.mpf(1)),
                    "ortho": 1 / mp.sqrt(L),
                    "forward": (mp.mpf(1) if inverse else mp.mpf(1) / L)}[norm]
    s = sc(m) * sc(n)
    A = [[mp.mpc(complex(x[r, c])) for c in range(n)] for r in range(m)]
    out = np.zeros((m, n), dtype=complex)
    for kr in range(m):
        for kc in range(n):
            tot = mp.fsum(
                A[r][c] * mp.expjpi(sgn * 2 * (mp.mpf((r * kr) % m) / m + mp.mpf((c * kc) % n) / n))
                for r in range(m) for c in range(n)
            )
            out[kr, kc] = complex(s * tot)
    return out


def case2_mp(family, x, direction="forward", norm="backward"):
    x = np.asarray(x)
    req = {"x": enc(x), "dimension": 2}
    if direction != "forward": req["direction"] = direction
    if norm != "backward": req["normalization"] = norm
    Xc = mp_dft2(x, direction == "inverse", norm)
    Xnp, _, _, _ = ref_numpy2(x, direction=direction, norm=norm)
    assert np.linalg.norm(Xc - Xnp) / max(np.linalg.norm(Xc), 1e-30) < 1e-13, family
    m, n = x.shape
    save("mpmath", family, req, expected_of2(Xc, np.fft.fftfreq(n), np.fft.fftfreq(m), [m, n], x, direction, norm, None))


rr, cc = np.meshgrid(np.arange(8), np.arange(12), indexing="ij")
case2("fft2_single_wave", np.cos(2 * np.pi * (2 * rr / 8.0 + 3 * cc / 12.0)), fs=120.0)
imp2 = np.zeros((8, 8)); imp2[0, 0] = 1.0
case2("fft2_impulse", imp2)
case2("fft2_real_pow2", rng2.normal(size=(16, 32)))
case2("fft2_composite_prime", rng2.normal(size=(15, 17)))
xc2 = rng2.normal(size=(12, 10)) + 1j * rng2.normal(size=(12, 10))
for norm in ("backward", "ortho", "forward"):
    case2(f"fft2_forward_norm_{norm}", xc2, norm=norm)
    case2(f"fft2_inverse_norm_{norm}", xc2, direction="inverse", norm=norm)
case2("fft2_pad_truncate", rng2.normal(size=(10, 14)), n2=[16, 8])
case2_mp("fft2_exact_real", rng2.normal(size=(7, 9)))
case2_mp("fft2_exact_complex_inverse_ortho", rng2.normal(size=(5, 6)) + 1j * rng2.normal(size=(5, 6)), direction="inverse", norm="ortho")
# FT-7: a 1-D x is the row vector [1, n] (MATLAB fft2 of a row vector); with n2 it is padded to more rows
def case2_row(family, v, n2=None):
    v = np.asarray(v)
    req = {"x": enc(v), "dimension": 2}
    if n2 is not None: req["n2"] = list(n2)
    X, fc, fr, s = ref_numpy2(v.reshape(1, -1), n2, "forward", "backward", None)
    save("python-control", family, req, expected_of2(X, fc, fr, s, v.reshape(1, -1), "forward", "backward", None))


case2_row("fft2_row_vector_1d", rng2.normal(size=9))
case2_row("fft2_row_vector_1d_padded", rng2.normal(size=6), n2=[4, 8])
save("python-control", "fft2_one_sided", {"x": enc(np.ones((4, 4))), "dimension": 2, "sides": "one"}, expected_error="E.VALIDATION.OPTION_CONFLICT")
save("python-control", "fft2_scalar_n", {"x": enc(np.ones((4, 4))), "dimension": 2, "n": 8}, expected_error="E.VALIDATION.OPTION_CONFLICT")
save("python-control", "fft2_n2_in_1d", {"x": enc(np.ones((4, 4))), "n2": [8, 8]}, expected_error="E.VALIDATION.OPTION_CONFLICT")
print("fft golden:", count)

# ---- published examples
E = f"examples/{OP}"
fs_ex = 1000.0
t_ex = np.arange(100) / fs_ex
x_ex = np.sin(2 * np.pi * 50 * t_ex) + 0.5 * np.sin(2 * np.pi * 120 * t_ex)
x2_ex = np.cos(2 * np.pi * (rr / 8.0 + 2 * cc / 12.0))
ex = {"request.json": {"x": enc(x_ex), "sample_rate_hz": fs_ex, "sides": "one"},
      "request.complex.json": {"x": enc(np.exp(2j * np.pi * 2 * np.arange(8) / 8)), "normalization": "ortho"},
      "request.fft2.json": {"x": enc(x2_ex), "dimension": 2},
      "request.error.json": {"x": enc(np.exp(2j * np.pi * 2 * np.arange(8) / 8)), "sides": "one"}}
ref = {"note": "numpy.fft (pocketfft); NOT MATLAB output"}
for name, req in ex.items():
    open(f"{E}/{name}", "w").write(json.dumps(req, indent=2, ensure_ascii=False) + "\n")
X1, f1, _ = ref_numpy(x_ex, sides="one", fs=fs_ex)
ref["request.json"] = {"X": [[float(z.real), float(z.imag)] for z in X1], "frequency": [float(v) for v in f1]}
X2, f2, _ = ref_numpy(np.exp(2j * np.pi * 2 * np.arange(8) / 8), norm="ortho")
ref["request.complex.json"] = {"X": [[float(z.real), float(z.imag)] for z in X2], "frequency": [float(v) for v in f2]}
X2d, fc2, fr2, _ = ref_numpy2(x2_ex)
ref["request.fft2.json"] = {"X": [[float(z.real), float(z.imag)] for z in X2d.ravel()], "frequency": [float(v) for v in fc2], "frequency_row": [float(v) for v in fr2]}
open(f"{E}/reference.python-control.json", "w").write(json.dumps(ref, indent=1) + "\n")
print("fft examples →", E)
