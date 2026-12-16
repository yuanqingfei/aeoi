"""Golden cases for signal.design.ellip (spec v0.4.66, 10.95).

Truth: scipy.signal.ellip(N, Rp, Rs, Wp, btype, analog, output='zpk') for z/p/k; the passband
edge is Wp, gain |H|^2 = 1/(1 + eps^2) there, and the derived stopband edge is obtained from
the elliptic prototype ratio 1/sqrt(m) (scipy's `_ellipdeg`) carried through the same
prewarp / frequency transform / inverse bilinear map as the filter. Stopband edges are checked
in the conformance rule by evaluating the returned filter there (~10^(-Rs/10)).
NOT MATLAB output.
"""
import hashlib
import json
import os
import platform
import shutil

import numpy as np
import scipy
from scipy import signal as sp
import scipy.signal._filter_design as fd

OP = "signal.design.ellip"
VER = "0.4.0"
ROOT = f"golden/python-control/{OP}/{VER}"
ENV = {
    "engine": "scipy.signal.ellip(..., output='zpk') + prototype stopband ratio 1/sqrt(m) from _ellipdeg through the same frequency map",
    "scipy": scipy.__version__,
    "numpy": np.__version__,
    "python": platform.python_version(),
    "note": "NOT MATLAB output; cutoff is the passband edge (MATLAB Wp); stopband edges are derived from order/Rp/Rs",
}
shutil.rmtree(ROOT, ignore_errors=True)
os.makedirs(ROOT)
count = {"success": 0, "error": 0}


def canon(o):
    return json.dumps(o, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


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


def req(n, rp, rs, typ="low", domain="digital", **kw):
    r = {"order": n, "type": typ, "domain": domain, "passband_ripple_db": rp, "stopband_attenuation_db": rs}
    r.update(kw)
    return r


def edges_of(r):
    if r["domain"] == "analog":
        if "cutoff_rad_s" in r:
            e = r["cutoff_rad_s"]
        else:
            e = [2 * np.pi * x for x in (r["cutoff_hz"] if isinstance(r["cutoff_hz"], list) else [r["cutoff_hz"]])]
        return np.atleast_1d(np.asarray(e, float))
    if "cutoff_normalized" in r:
        e = r["cutoff_normalized"]
    else:
        fs = r["sample_rate_hz"]
        e = [x / (fs / 2) for x in (r["cutoff_hz"] if isinstance(r["cutoff_hz"], list) else [r["cutoff_hz"]])]
    return np.atleast_1d(np.asarray(e, float))


def stop_edges(r):
    analog = r["domain"] == "analog"
    e = edges_of(r)
    rp, rs, n = r["passband_ripple_db"], r["stopband_attenuation_db"], r["order"]
    eps2 = 10 ** (rp / 10) - 1
    ck1 = eps2 / (10 ** (rs / 10) - 1)
    m = fd._ellipdeg(n, ck1)
    ratio = 1.0 / np.sqrt(m)
    w = e if analog else 4.0 * np.tan(np.pi * e / 2.0)
    if len(w) == 1:
        ws = np.array([w[0] * ratio]) if r["type"] == "low" else np.array([w[0] / ratio])
    else:
        w0 = np.sqrt(w[0] * w[1]); bw = w[1] - w[0]
        if r["type"] == "bandpass":
            disc = np.sqrt((ratio * bw) ** 2 + 4 * w0 * w0)
            ws = np.array([(disc - ratio * bw) / 2, (disc + ratio * bw) / 2])
        else:
            disc = np.sqrt(bw * bw + 4 * ratio * ratio * w0 * w0)
            ws = np.array([(disc - bw) / (2 * ratio), (disc + bw) / (2 * ratio)])
    if analog:
        return ws, ws / w
    wn = 2.0 / np.pi * np.arctan(ws / 4.0)
    return wn, wn / e


def truth(r):
    analog = r["domain"] == "analog"
    e = edges_of(r)
    wn = list(e) if analog else list(e)
    if analog and "cutoff_hz" in r:
        wn = [2 * np.pi * x for x in (r["cutoff_hz"] if isinstance(r["cutoff_hz"], list) else [r["cutoff_hz"]])]
    z, p, k = sp.ellip(r["order"], r["passband_ripple_db"], r["stopband_attenuation_db"],
                       wn if len(wn) > 1 else wn[0], btype=r["type"], analog=analog, output="zpk")
    se, tr = stop_edges(r)
    return z, p, k, se, tr


def success(family, request):
    r = request
    z, p, k, se, tr = truth(r)
    e = edges_of(r)
    rp = r["passband_ripple_db"]
    expected = {
        "z_true": [[float(x.real), float(x.imag)] for x in z],
        "p_true": [[float(x.real), float(x.imag)] for x in p],
        "k_true": float(k),
        "analog": r["domain"] == "analog",
        "edges": [float(x) for x in e],
        "type": r["type"],
        "order": r["order"],
        "rp": rp,
        "rs": r["stopband_attenuation_db"],
        "edge_gain_target": float(1.0 / (1.0 + 10 ** (rp / 10) - 1)),
        "stop_edges": [float(x) for x in se],
        "transition_ratio": [float(x) for x in np.atleast_1d(tr)],
    }
    S.save(family, r, expected=expected)


def error(family, request, code):
    S.save(family, request, expected_error=code)


# successes
success("low_digital_o5", req(5, 1, 40, cutoff_normalized=0.3))
success("low_digital_o3", req(3, 0.5, 60, cutoff_normalized=0.2))
success("high_digital_o6", req(6, 1, 30, "high", cutoff_normalized=0.4))
success("bandpass_digital_o4", req(4, 1, 40, "bandpass", cutoff_normalized=[0.2, 0.5]))
success("bandstop_digital_o4", req(4, 1, 40, "bandstop", cutoff_normalized=[0.2, 0.5]))
success("low_analog_o5", req(5, 1, 40, domain="analog", cutoff_rad_s=2.0))
success("low_analog_hz_o4", req(4, 1, 40, domain="analog", cutoff_hz=10.0))
success("low_digital_hz_o4", req(4, 1, 30, cutoff_hz=20.0, sample_rate_hz=100.0))
success("low_digital_o1", req(1, 1, 40, cutoff_normalized=0.3))
success("low_digital_o2", req(2, 1, 20, cutoff_normalized=0.3))
success("low_digital_o8", req(8, 0.5, 80, cutoff_normalized=0.25))
success("low_digital_o10_rp3", req(10, 3, 20, cutoff_normalized=0.35))
success("low_digital_o20_ba", req(20, 1, 80, cutoff_normalized=0.01))
success("bandpass_analog_o4", req(4, 1, 40, "bandpass", domain="analog", cutoff_rad_s=[2.0, 5.0]))
success("bandstop_analog_o4", req(4, 1, 40, "bandstop", domain="analog", cutoff_rad_s=[2.0, 5.0]))
success("low_digital_o30", req(30, 1, 100, cutoff_normalized=0.2))

# errors
error("rs_not_above_rp", req(5, 2, 1, cutoff_normalized=0.3), "E.VALIDATION.RANGE")
error("rp_zero", req(5, 0, 40, cutoff_normalized=0.3), "E.VALIDATION.SCHEMA")
error("rs_zero", req(5, 1, 0, cutoff_normalized=0.3), "E.VALIDATION.SCHEMA")
error("order_above_limit", req(31, 1, 40, cutoff_normalized=0.3), "E.VALIDATION.RANGE")
error("missing_cutoff", {"order": 5, "type": "low", "domain": "digital", "passband_ripple_db": 1, "stopband_attenuation_db": 40}, "E.VALIDATION.OPTION_CONFLICT")
error("above_nyquist", req(5, 1, 40, cutoff_hz=60.0, sample_rate_hz=100.0), "E.DOMAIN.ABOVE_NYQUIST")
error("band_order_mismatch", req(5, 1, 40, "bandpass", cutoff_normalized=0.3), "E.VALIDATION.SHAPE")
error("normalized_with_fs", req(5, 1, 40, cutoff_normalized=0.3, sample_rate_hz=100.0), "E.VALIDATION.OPTION_CONFLICT")
error("cutoff_hz_no_fs", req(5, 1, 40, cutoff_hz=20.0), "E.VALIDATION.OPTION_CONFLICT")

# examples
E = f"examples/{OP}"
os.makedirs(E, exist_ok=True)
ex = {
    "request.json": req(5, 1, 40, cutoff_normalized=0.3),
    "request.bandpass.json": req(4, 1, 40, "bandpass", cutoff_normalized=[0.2, 0.5]),
    "request.analog.json": req(5, 1, 40, domain="analog", cutoff_rad_s=2.0),
    "request.error.json": req(5, 2, 1, cutoff_normalized=0.3),
}
for name, rq in ex.items():
    with open(f"{E}/{name}", "w") as f:
        json.dump(rq, f, indent=2, ensure_ascii=False); f.write("\n")
ref = {"note": "scipy.signal.ellip zpk + stopband edges from prototype ratio 1/sqrt(m) through the same frequency map; NOT MATLAB output"}
for name, rq in ex.items():
    fn = name
    if name == "request.error.json":
        ref[fn] = {"expected_error": "E.VALIDATION.RANGE"}
        continue
    z, p, k, se, tr = truth(rq)
    e = edges_of(rq)
    ref[fn] = {"z_true": [[float(x.real), float(x.imag)] for x in z], "p_true": [[float(x.real), float(x.imag)] for x in p],
               "k_true": float(k), "analog": rq["domain"] == "analog", "edges": [float(x) for x in e],
               "type": rq["type"], "order": rq["order"], "rp": rq["passband_ripple_db"], "rs": rq["stopband_attenuation_db"],
               "edge_gain_target": float(1.0 / (1.0 + 10 ** (rq["passband_ripple_db"] / 10) - 1)),
               "stop_edges": [float(x) for x in se], "transition_ratio": [float(x) for x in np.atleast_1d(tr)]}
with open(f"{E}/reference.python-control.json", "w") as f:
    json.dump(ref, f, indent=1, ensure_ascii=False); f.write("\n")
parity = """# Parity test spec — signal.design.ellip 0.4.0 (AEOI v0.4.66-draft)
operator: signal.design.ellip
references:
  - {engine: scipy, version: "%s", role: dev_reference, status: active,
     generator: scripts/golden/gen_golden_ellip.py, golden_store: "golden/python-control/signal.design.ellip/0.4.0/*.json",
     note: "z/p/k via scipy.signal.ellip(..., output='zpk'); passband edge = Wp; stopband edges via prototype ratio 1/sqrt(m); NOT MATLAB output"}
  - {engine: MATLAB, role: ground_truth, status: planned, note: "ellip(n,Rp,Rs,Wp) uses Wp as the passband edge; MATLAB defaults and edge semantics should be confirmed by a MATLAB run"}
runner: "python3 -I conformance/aeoi_conformance.py run --impl rust/target/release/aeoi-mcp --operators signal.design.ellip; cargo test --release -p aeoi-numeric --test examples_numeric"
tolerance_class: T1
compare:
  z / p / k: "zero and pole sets matched to the scipy golden with 1e-10 relative tolerance (1e-12 for moderate orders; order 30 elliptic roots are ill-conditioned); k relative 1e-10"
  passband edges: "|H(edge)|^2 · (1 + eps^2) = 1 at every passband edge, recomputed from the returned sos (digital) or zpk (analog); eps^2 = 10^(Rp/10) - 1"
  stopband edges: "returned stopband_edge equals the golden derived edge (1e-9) and |H(stopband_edge)|^2 ≈ 10^(-Rs/10) (relative 1e-8, recomputed by the runner)"
  transition_ratio: "elementwise stopband_edge / passband_edge (scalar for low/high, two values for bandpass/bandstop)"
  descriptor: "order, type, domain, passband_ripple_db, stopband_attenuation_db, edge_meaning=passband_edge"
  warnings: "W.NUMERICAL.ILL_CONDITIONED exactly when the b/a response deviates > 1e-8 from zpk (runner recomputes)"
conformance_compare:
  recomputed: "runner checks z/p/k against the scipy golden, evaluates the returned sos/zpk at the passband and derived stopband edges, recomputes the b/a deviation and the warning; no self-reported value is used"
  equivalence: "zero/pole order is irrelevant; b/a is compared through its response; sos pairing may differ"
case_families:
  - {name: "digital successes", n: 12, note: "low/high/bandpass/bandstop, order 1/2/3/4/5/6/8/10/20/30, cutoff_normalized or cutoff_hz+fs; includes high-order b/a warning"}
  - {name: "analog successes", n: 4, note: "low via cutoff_rad_s/cutoff_hz, bandpass/bandstop; sos = null, analog zpk + derived stopband edges"}
  - {name: errors, n: 9, expect: "RANGE ×2 (Rs <= Rp, order 31), SCHEMA ×2 (Rp = 0, Rs = 0), OPTION_CONFLICT ×3 (missing cutoff, normalized + fs, cutoff_hz without fs), SHAPE (bandpass with one edge), ABOVE_NYQUIST"}
pass_rule: "all cases within tolerance; expected-error cases return the same code; expected warnings present; every emitted code declared in the manifest; outputs validate against envelope+output schema"
""" % ENV["scipy"]
with open(f"{E}/parity.yaml", "w") as f:
    f.write(parity)
print("ellip golden:", count["success"], "success +", count["error"], "errors")
