"""Golden cases for signal.rate.decimate (spec v0.4.65, 10.94).

Truth: MATLAB's default decimation — Chebyshev type I lowpass, order 8, passband ripple
0.05 dB, normalised cutoff 0.8/r, zero-phase filtering with the MATLAB filtfilt odd-extension
length (nfact = 3*2L = 24 for the four second-order sections), then keep every r-th sample.
The reference applies scipy.signal.cheby1(8, 0.05, 0.8/r, output='sos') and
scipy.signal.sosfiltfilt(..., padlen=24), then y[..., ::r]. Note: scipy.signal.decimate uses a
different default padlen and is NOT the reference. NOT MATLAB output.
"""
import hashlib
import json
import os
import platform
import shutil

import numpy as np
import scipy
from scipy import signal as sp

OP = "signal.rate.decimate"
VER = "0.4.0"
ROOT = f"golden/python-control/{OP}/{VER}"
ENV = {
    "engine": "scipy.signal.cheby1(8, 0.05, 0.8/r, output='sos') + sosfiltfilt(padlen=24, MATLAB odd extension) + y[..., ::r]",
    "scipy": scipy.__version__,
    "numpy": np.__version__,
    "python": platform.python_version(),
    "note": "NOT MATLAB output; pads=24 matches MATLAB filtfilt's 3*2L odd extension; scipy.signal.decimate's default padlen is NOT used",
}
shutil.rmtree(ROOT, ignore_errors=True)
os.makedirs(ROOT)
count = {"success": 0, "error": 0}


def canon(o):
    return json.dumps(o, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def enc(a):
    a = np.asarray(a, dtype=float)
    return {"dtype": "f64", "shape": list(a.shape), "data": [float(x) for x in a.ravel()]}


def req(x, r):
    return {"x": enc(x), "r": int(r)}


def truth(x, r):
    x = np.asarray(x, dtype=float)
    sos = sp.cheby1(8, 0.05, 0.8 / r, output="sos")
    y = sp.sosfiltfilt(sos, x, padlen=24, axis=-1)[..., ::r]
    return y


class Saver:
    def __init__(self):
        self.n = 0

    def save(self, family, request, expected=None, expected_error=None):
        case = {"spec": "aeoi/0.4", "operator": OP, "operator_version": VER, "case_family": family,
                "request": request, "reference_env": ENV}
        if expected is not None:
            case["expected"] = expected
        if expected_error is not None:
            case["expected_error"] = expected_error
        h = hashlib.sha256(canon(case).encode()).hexdigest()[:12]
        with open(f"{ROOT}/{family}_{h}.json", "w") as f:
            json.dump(case, f, indent=1, ensure_ascii=False, allow_nan=False)
        count["error" if expected_error else "success"] += 1
        self.n += 1


S = Saver()


def success(family, x, r):
    x = np.asarray(x, dtype=float)
    y = truth(x, r)
    n = x.shape[-1]
    ch = 1 if x.ndim == 1 else x.shape[0]
    expected = {"y": enc(y), "r": r, "input_length": n, "output_length": int(np.ceil(n / r)), "channels": ch,
                "filter_order": 8, "passband_ripple_db": 0.05, "cutoff_normalized": 0.8 / r, "filter_form": "sos"}
    S.save(family, req(x, r), expected=expected)


def error(family, request, code):
    S.save(family, request, expected_error=code)


rng = np.random.default_rng(20261216)
t60 = np.arange(60) / 20.0
t64 = np.arange(64) / 16.0
t100 = np.arange(100) / 25.0
t25 = np.arange(25) / 10.0
t48 = np.arange(48) / 12.0
t90 = np.arange(90) / 20.0
t96 = np.arange(96) / 24.0
t120 = np.arange(120) / 30.0

success("sine_r3", np.sin(2 * np.pi * 1.3 * t60) + 0.2 * rng.standard_normal(60), 3)
success("random_r2", rng.standard_normal(64), 2)
success("random_r5", rng.standard_normal(100), 5)
success("short_n25_r2", rng.standard_normal(25), 2)
success("two_channels_r4", np.vstack([np.sin(2 * np.pi * 0.7 * t48), rng.standard_normal(48)]), 4)
success("three_channels_r7", np.vstack([np.sin(2 * np.pi * 0.5 * t90), np.cos(2 * np.pi * 1.1 * t90), rng.standard_normal(90)]), 7)
success("constant_r3", np.full(60, 2.5), 3)
success("impulse_r3", np.array([1.0] + [0.0] * 59), 3)
success("sine_r8", np.sin(2 * np.pi * 0.9 * t96), 8)
success("long_r10", rng.standard_normal(120), 10)
success("r_large_50", np.sin(2 * np.pi * 0.3 * t100), 50)

# errors
error("short_signal_n24", req(np.ones(24), 2), "E.VALIDATION.SHAPE")
error("r_one", req(np.ones(60), 1), "E.VALIDATION.SCHEMA")
error("r_zero", req(np.ones(60), 0), "E.VALIDATION.SCHEMA")
error("r_too_large", req(np.ones(60), 100001), "E.VALIDATION.SCHEMA")
error("complex_input", {"x": {"dtype": "c128", "shape": [30], "data": [[float(i) * 0.1, 0.2] for i in range(30)]}, "r": 2}, "E.VALIDATION.DTYPE")
error("three_dimensional_x", {"x": {"dtype": "f64", "shape": [2, 2, 30], "data": [0.1] * 120}, "r": 2}, "E.VALIDATION.SHAPE")

# examples
E = f"examples/{OP}"
os.makedirs(E, exist_ok=True)
ex = {
    "request.json": req(np.sin(2 * np.pi * 1.3 * t60) + 0.2 * rng.standard_normal(60), 3),
    "request.multi.json": req(np.vstack([np.sin(2 * np.pi * 0.7 * t48), rng.standard_normal(48)]), 4),
    "request.constant.json": req(np.full(60, 2.5), 3),
    "request.error.json": req(np.ones(60), 1),
}
for name, rq in ex.items():
    with open(f"{E}/{name}", "w") as f:
        json.dump(rq, f, indent=2, ensure_ascii=False); f.write("\n")
ref = {"note": "scipy.signal.cheby1(8,0.05,0.8/r,sos) + sosfiltfilt(padlen=24) + y[..., ::r]; MATLAB odd-extension convention; NOT MATLAB output"}
for name, rq in ex.items():
    if name == "request.error.json":
        ref[name] = {"expected_error": "E.VALIDATION.SCHEMA"}
        continue
    x = np.asarray(rq["x"]["data"], dtype=float).reshape(rq["x"]["shape"])
    r = rq["r"]
    y = truth(x, r)
    ref[name] = {"y": enc(y), "r": r, "input_length": x.shape[-1], "output_length": int(np.ceil(x.shape[-1] / r)),
                 "channels": 1 if x.ndim == 1 else x.shape[0], "filter_order": 8, "passband_ripple_db": 0.05,
                 "cutoff_normalized": 0.8 / r, "filter_form": "sos"}
with open(f"{E}/reference.python-control.json", "w") as f:
    json.dump(ref, f, indent=1, ensure_ascii=False); f.write("\n")
parity = """# Parity test spec — signal.rate.decimate 0.4.0 (AEOI v0.4.65-draft)
operator: signal.rate.decimate
references:
  - {engine: scipy, version: "%s", role: dev_reference, status: active,
     generator: scripts/golden/gen_golden_decimate.py, golden_store: "golden/python-control/signal.rate.decimate/0.4.0/*.json",
     note: "cheby1(8,0.05,0.8/r,sos) + sosfiltfilt(padlen=24, MATLAB odd extension) + downsample; NOT MATLAB output"}
  - {engine: MATLAB, role: ground_truth, status: planned, note: "decimate(x,r): Chebyshev I order 8, 0.05 dB, 0.8/r, zero-phase filtfilt, y[1:r:end]"}
runner: "python3 -I conformance/aeoi_conformance.py run --impl rust/target/release/aeoi-mcp --operators signal.rate.decimate; cargo test --release -p aeoi-numeric --test examples_numeric"
tolerance_class: T2
compare:
  y: "same shape as reference; max |Δy| / max(1, max|y_ref|) ≤ 1e-9 (scipy reference and the AEOI cheby1/filtfilt path agree to ~1e-14)"
  r / lengths / channels: "exact echo: r, input_length, output_length = ceil(n/r), channels"
  filter: "filter_order = 8, passband_ripple_db = 0.05, cutoff_normalized = 0.8/r, filter_form = sos"
conformance_compare:
  recomputed: "runner compares y to the scipy golden reference (cheby1 + sosfiltfilt padlen=24 + downsample), checks shapes and all descriptor fields; no self-reported check is used"
  equivalence: "y is deterministic; no alternative edge convention is accepted (MATLAB odd extension is part of the contract)"
case_families:
  - {name: "1-D successes", n: 9, note: "sine/random/constant/impulse, r = 2,3,5,8,10,50; includes n=25 (just above nfact)"}
  - {name: "multi-channel successes", n: 2, note: "2 and 3 channels, rows are channels"}
  - {name: errors, n: 6, expect: "SHAPE ×2 (n=24 short, 3-D x), SCHEMA ×3 (r=1, r=0, r=100001), DTYPE (complex x)"}
pass_rule: "all cases within tolerance; expected-error cases return the same code; expected warnings present; every emitted code declared in the manifest; outputs validate against envelope+output schema"
""" % ENV["scipy"]
with open(f"{E}/parity.yaml", "w") as f:
    f.write(parity)
print("decimate golden:", count["success"], "success +", count["error"], "errors")
