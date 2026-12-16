"""Golden cases for control.lti.nichols (spec v0.4.67, 10.96).

Truth: evaluate the SISO open-loop response G(jω) on the requested grid with numpy (tf Horner,
zpk product, ss solve); magnitude_db = 20·log10|G|; phase_deg follows the bode convention
(atan2, first point wrapped into (center−180, center+180], later points unwrapped by wrapped
differences; or every point wrapped when unwrap = false). NOT MATLAB output.
"""
import hashlib
import json
import math
import os
import platform
import shutil

import numpy as np
import scipy

OP = "control.lti.nichols"
VER = "0.4.0"
ROOT = f"golden/python-control/{OP}/{VER}"
ENV = {
    "engine": "numpy evaluation of G(jω) (tf Horner / zpk product / ss solve) + bode phase unwrap rule",
    "numpy": np.__version__,
    "scipy": scipy.__version__,
    "python": platform.python_version(),
    "note": "NOT MATLAB output; same frequency grid, evaluation and phase convention as control.lti.bode",
}
shutil.rmtree(ROOT, ignore_errors=True)
os.makedirs(ROOT)
count = {"success": 0, "error": 0}


def canon(o):
    return json.dumps(o, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def enc(a):
    a = np.asarray(a, dtype=float)
    return {"dtype": "f64", "shape": list(a.shape), "data": [float(x) for x in a.ravel()]}


def wrap_to(p, c):
    return p - 360.0 * math.ceil((p - c - 180.0) / 360.0)


def eval_sys(s, w):
    kind = s["kind"]
    if kind == "tf":
        num, den = np.array(s["num"], float), np.array(s["den"], float)
        if s["ts"] > 0:
            z = np.exp(1j * w * s["ts"])
            return np.polyval(num, z) / np.polyval(den, z)
        return np.polyval(num, 1j * w) / np.polyval(den, 1j * w)
    if kind == "zpk":
        z = np.array([complex(a, b) for a, b in s["z"]], complex)
        p = np.array([complex(a, b) for a, b in s["p"]], complex)
        x = np.exp(1j * w * s["ts"]) if s["ts"] > 0 else 1j * w
        return s["k"] * np.prod(x[..., None] - z, axis=-1) / np.prod(x[..., None] - p, axis=-1)
    A, B, C, D = (np.asarray(s[k]["data"], float).reshape(s[k]["shape"]) for k in "ABCD")
    out = []
    for wi in w:
        x = np.exp(1j * wi * s["ts"]) if s["ts"] > 0 else 1j * wi
        out.append((C @ np.linalg.solve(x * np.eye(A.shape[0]) - A, B) + D)[0, 0])
    return np.array(out)


def truth(req):
    s = req["system"]
    f = req["frequency"]
    if f["mode"] == "explicit":
        vals = np.array([float(x) for x in f["values"]], float)
        w = vals * 2 * np.pi if f["unit"] == "Hz" else vals
    else:
        lo, hi = float(f["min"]), float(f["max"])
        if f["unit"] == "Hz":
            lo, hi = lo * 2 * np.pi, hi * 2 * np.pi
        w = np.geomspace(lo, hi, int(f["n"]))
    h = eval_sys(s, w)
    mag = 20.0 * np.log10(np.abs(h))
    ph_opt = req.get("phase", {})
    unwrap = ph_opt.get("unwrap", True)
    center = ph_opt.get("center", 0.0) if "center" in ph_opt else ph_opt.get("branch_center_deg", 0.0)
    ph = []
    prev_arg = None
    prev_phase = 0.0
    for v in h:
        if abs(v) == 0.0:
            mag[len(ph)] = float("-inf")
            ph.append(float("nan"))
            continue
        arg = math.degrees(math.atan2(v.imag, v.real))
        if unwrap and prev_arg is not None:
            p = prev_phase + wrap_to(arg - prev_arg, 0.0)
        else:
            p = wrap_to(arg, center)
        ph.append(p)
        prev_arg = arg
        prev_phase = p
    return w, mag, np.array(ph), h, unwrap, center


class Saver:
    def __init__(self):
        self.n = 0

    def save(self, family, request, expected=None, expected_error=None, extra=None):
        case = {"spec": "aeoi/0.4", "operator": OP, "operator_version": VER, "case_family": family,
                "request": request, "reference_env": ENV}
        if expected is not None:
            case["expected"] = expected
        if expected_error is not None:
            case["expected_error"] = expected_error
        if extra:
            case.update(extra)
        h = hashlib.sha256(canon(case).encode()).hexdigest()[:12]
        with open(f"{ROOT}/{family}_{h}.json", "w") as f:
            json.dump(case, f, indent=1, ensure_ascii=False, allow_nan=False)
        count["error" if expected_error else "success"] += 1
        self.n += 1


S = Saver()


def req(sysd, frequency, phase=None):
    r = {"system": sysd, "frequency": frequency}
    if phase is not None:
        r["phase"] = phase
    return r


def freq_log(lo, hi, n, unit="rad/s"):
    return {"mode": "logspace", "min": lo, "max": hi, "n": n, "unit": unit}


def freq_exp(vals, unit="rad/s"):
    return {"mode": "explicit", "values": [float(v) for v in vals], "unit": unit}


def tf(num, den, ts=0.0):
    return {"kind": "tf", "num": [float(x) for x in num], "den": [float(x) for x in den], "ts": float(ts)}


def ss(A, B, C, D, ts=0.0):
    return {"kind": "ss", "A": enc(A), "B": enc(B), "C": enc(C), "D": enc(D), "ts": float(ts)}


def zpk(z, p, k, ts=0.0):
    return {"kind": "zpk", "z": [[float(a), float(b)] for a, b in z], "p": [[float(a), float(b)] for a, b in p], "k": float(k), "ts": float(ts)}


def encode(v):
    if isinstance(v, float) and math.isinf(v):
        return "-Inf" if v < 0 else "Inf"
    if isinstance(v, float) and math.isnan(v):
        return "NaN"
    return float(v)


def success(family, r):
    w, mag, ph, h, unwrap, center = truth(r)
    expected = {"w": [float(x) for x in w], "magnitude_db": [encode(float(x)) for x in mag],
                "phase_deg": [encode(float(x)) for x in ph], "h": [[float(z.real), float(z.imag)] for z in h],
                "phase_convention": "unwrapped" if unwrap else "wrapped", "branch_center_deg": float(center),
                "critical_point": {"phase_deg": -180.0, "magnitude_db": 0.0},
                "zero_on_grid": int(np.sum(np.abs(h) == 0))}
    extra = {"expect_postcondition_failed": ["all_finite"]} if family == "zero_on_grid" else None
    S.save(family, r, expected=expected, extra=extra)


def error(family, r, code):
    S.save(family, r, expected_error=code)


# ---- successes
success("tf_first_order_log", req(tf([1.0], [1.0, 1.0]), freq_log(0.1, 10.0, 51)))
success("tf_second_order_log", req(tf([2.0], [1.0, 3.0, 2.0]), freq_log(0.01, 100.0, 61)))
success("tf_third_order_log", req(tf([1.0, 1.0], [1.0, 3.0, 2.0, 0.0]), freq_log(0.01, 100.0, 61)))
success("tf_explicit_rad_s", req(tf([1.0, 2.0], [1.0, 5.0]), freq_exp([0.01, 0.1, 0.5, 1.0, 2.0, 10.0, 100.0])))
success("tf_hz_explicit", req(tf([1.0], [1.0, 1.0]), freq_exp([0.1, 1.0, 10.0, 100.0], unit="Hz")))
success("tf_hz_log", req(tf([3.0], [1.0, 2.0, 4.0]), freq_log(0.05, 50.0, 31, unit="Hz")))
success("zpk_second", req(zpk([[-2.0, 0.0]], [[0.0, 0.0], [-1.0, 0.0]], 3.0), freq_log(0.05, 20.0, 41)))
success("ss_coupled", req(ss([[0.0, 1.0], [-4.0, -0.4]], [[0.0], [1.0]], [[1.0, 0.0]], [[0.0]]), freq_log(0.1, 20.0, 41)))
success("discrete_tf", req(tf([0.2], [1.0, -0.5], ts=0.1), freq_log(0.5, 31.0, 41)))
success("unstable_tf", req(tf([1.0], [1.0, -1.0]), freq_log(0.05, 10.0, 41)))
success("phase_wrapped_default_center", req(tf([1.0], [1.0, 1.0]), freq_log(0.1, 100.0, 41), {"unwrap": False}))
success("phase_center_minus180", req(tf([1.0], [1.0, 1.0]), freq_exp([0.1, 1.0, 10.0, 100.0]), {"unwrap": False, "branch_center_deg": -180.0}))
success("static_gain", req(tf([2.0], [1.0]), freq_exp([0.5, 1.0, 2.0])))
success("zero_on_grid", req(tf([1.0, 0.0, 1.0], [1.0, 2.0, 2.0]), freq_exp([0.5, 1.0, 2.0])))
success("high_order", req(tf([1.0], [1.0, 6.0, 15.0, 20.0, 15.0, 6.0, 1.0]), freq_log(0.01, 100.0, 61)))

# ---- errors
error("mimo_not_supported", req({"kind": "tf", "num": [[[1.0], [1.0]], [[1.0], [1.0]]], "den": [[[1.0, 1.0], [1.0, 1.0]], [[1.0, 1.0], [1.0, 1.0]]], "ts": 0.0}, freq_log(0.1, 10.0, 11)), "E.DOMAIN.MIMO_NOT_SUPPORTED")
error("grid_not_increasing", req(tf([1.0], [1.0, 1.0]), freq_exp([1.0, 0.5, 2.0])), "E.VALIDATION.GRID")
error("above_nyquist_discrete", req(tf([1.0], [1.0, -0.5], ts=0.1), freq_exp([1.0, 2.0, 40.0])), "E.DOMAIN.ABOVE_NYQUIST")
error("missing_frequency", {"system": tf([1.0], [1.0, 1.0])}, "E.VALIDATION.SCHEMA")
error("improper_tf", req(tf([1.0, 0.0, 0.0], [1.0, 1.0]), freq_log(0.1, 10.0, 11)), "E.DOMAIN.IMPROPER_SYSTEM")
error("logspace_min_ge_max", req(tf([1.0], [1.0, 1.0]), freq_log(10.0, 1.0, 11)), "E.VALIDATION.RANGE")

# ---- examples
E = f"examples/{OP}"
os.makedirs(E, exist_ok=True)
ex = {
    "request.json": req(tf([2.0], [1.0, 3.0, 2.0]), freq_log(0.01, 100.0, 61)),
    "request.hz.json": req(tf([1.0], [1.0, 1.0]), freq_exp([0.1, 1.0, 10.0, 100.0], unit="Hz")),
    "request.wrapped.json": req(tf([1.0], [1.0, 1.0]), freq_log(0.1, 100.0, 41), {"unwrap": False}),
    "request.error.json": req({"kind": "tf", "num": [[[1.0], [1.0]], [[1.0], [1.0]]], "den": [[[1.0, 1.0], [1.0, 1.0]], [[1.0, 1.0], [1.0, 1.0]]], "ts": 0.0}, freq_log(0.1, 10.0, 11)),
}
for name, rq in ex.items():
    with open(f"{E}/{name}", "w") as f:
        json.dump(rq, f, indent=2, ensure_ascii=False); f.write("\n")
ref = {"note": "numpy evaluation of G(jω) + bode phase unwrap; critical point (−180°, 0 dB); NOT MATLAB output"}
for name, rq in ex.items():
    if name == "request.error.json":
        ref[name] = {"expected_error": "E.DOMAIN.MIMO_NOT_SUPPORTED"}
        continue
    w, mag, ph, h, unwrap, center = truth(rq)
    ref[name] = {"w": [float(x) for x in w], "magnitude_db": [encode(float(x)) for x in mag], "phase_deg": [encode(float(x)) for x in ph],
                 "h": [[float(z.real), float(z.imag)] for z in h], "phase_convention": "unwrapped" if unwrap else "wrapped",
                 "branch_center_deg": float(center), "critical_point": {"phase_deg": -180.0, "magnitude_db": 0.0}}
with open(f"{E}/reference.python-control.json", "w") as f:
    json.dump(ref, f, indent=1, ensure_ascii=False); f.write("\n")
parity = """# Parity test spec — control.lti.nichols 0.5.0 (AEOI v0.4.67-draft)
operator: control.lti.nichols
references:
  - {engine: numpy, version: "%s", role: dev_reference, status: active,
     generator: scripts/golden/gen_golden_nichols.py, golden_store: "golden/python-control/control.lti.nichols/0.4.0/*.json",
     note: "evaluate G(jω) on the requested grid; magnitude 20·log10|G| (dB); phase follows the bode unwrap / branch-center convention; critical point (−180°, 0 dB); NOT MATLAB output"}
  - {engine: MATLAB, role: ground_truth, status: planned, note: "[mag,phase,w] = nichols(sys) plots dB vs phase; MATLAB's automatic frequency choice is not used (the grid is explicit, as in bode)"}
runner: "python3 -I conformance/aeoi_conformance.py run --impl rust/target/release/aeoi-mcp --operators control.lti.nichols; cargo test --release -p aeoi-control --test examples"
tolerance_class: T2
compare:
  w: "same grid as the reference (rad/s converted from Hz)"
  magnitude_db: "max|Δ|/max(1, max|mag_ref|) ≤ 1e-10; |G| = 0 is \"-Inf\" (W.NUMERICAL.ZERO_ON_GRID)"
  phase_deg: "same phase convention as bode (unwrap default true, branch_center_deg default 0); max|Δ| ≤ 1e-9 deg modulo the requested branch; |G| = 0 is \"NaN\""
  h: "c128 [nw]; max|Δh|/max(1, max|h_ref|) ≤ 1e-10"
  critical_point: "exactly {phase_deg: −180, magnitude_db: 0}"
conformance_compare:
  recomputed: "runner compares w / magnitude_db / phase_deg / h to the numpy golden; |G| = 0 is checked as −Inf / NaN with the warning; h is related to magnitude and phase"
  equivalence: "no reordering; the grid order is part of the contract (phase unwrap depends on it)"
case_families:
  - {name: tf / zpk / ss successes, n: 12, note: "first/second/third order, explicit rad/s and Hz, logspace, unstable, static gain, discrete, high order"}
  - {name: phase options, n: 2, note: "unwrap=false with default center 0 and with center −180"}
  - {name: zero on grid, n: 1, note: "G(j1) = 0: magnitude −Inf, phase NaN, W.NUMERICAL.ZERO_ON_GRID"}
  - {name: errors, n: 6, expect: "MIMO_NOT_SUPPORTED, GRID, ABOVE_NYQUIST, SCHEMA (missing frequency), RANGE (logspace min ≥ max), IMPROPER_SYSTEM"}
pass_rule: "all cases within tolerance; expected-error cases return the same code; expected warnings present; every emitted code declared in the manifest; outputs validate against envelope+output schema"
""" % ENV["numpy"]
with open(f"{E}/parity.yaml", "w") as f:
    f.write(parity)
print("nichols golden:", count["success"], "success +", count["error"], "errors")
