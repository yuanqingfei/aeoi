"""Golden cases for control.analysis.rlocus (spec v0.4.65, 10.93).

Truth: closed-loop poles = roots of den + k*num computed by numpy.roots for each gain
(continuous s or discrete z); the default gain grid is [0] + 200 log-spaced gains from
1e-3*kappa to 1e3*kappa with kappa = ||den||_1 / max(||num||_1, tiny) (G = 0 -> kappa = 1).
Roots are stored column-wise (one column per gain), each column sorted by (real, imag).
NOT MATLAB output.
"""
import hashlib
import json
import os
import platform
import shutil

import numpy as np
import scipy

OP = "control.analysis.rlocus"
VER = "0.4.0"
ROOT = f"golden/python-control/{OP}/{VER}"
ENV = {
    "engine": "numpy.roots of den + k*num; default gain grid 0 + 200 log-spaced [1e-3*kappa, 1e3*kappa]",
    "numpy": np.__version__,
    "scipy": scipy.__version__,
    "python": platform.python_version(),
    "note": "NOT MATLAB output; roots are the characteristic-polynomial roots; no breakaway/asymptote analysis",
}
shutil.rmtree(ROOT, ignore_errors=True)
os.makedirs(ROOT)
count = {"success": 0, "error": 0}


def canon(o):
    return json.dumps(o, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def enc(a):
    a = np.asarray(a, dtype=float)
    return {"dtype": "f64", "shape": list(a.shape), "data": [float(x) for x in a.ravel()]}


def dec(o):
    return np.asarray(o["data"], dtype=float).reshape(o["shape"])


def strip(p):
    p = list(p)
    while len(p) > 1 and p[0] == 0.0:
        p.pop(0)
    return p


def req_tf(num, den, ts=0.0, k=None):
    r = {"system": {"kind": "tf", "num": [float(x) for x in num], "den": [float(x) for x in den], "ts": float(ts)}}
    if k is not None:
        r["k"] = [float(x) for x in k]
    return r


def req_ss(A, B, C, D, ts=0.0, k=None):
    r = {"system": {"kind": "ss", "A": enc(A), "B": enc(B), "C": enc(C), "D": enc(D), "ts": float(ts)}}
    if k is not None:
        r["k"] = [float(x) for x in k]
    return r


def req_zpk(z, p, k, ts=0.0, gains=None):
    r = {"system": {"kind": "zpk", "z": [[float(a), float(b)] for a, b in z],
                    "p": [[float(a), float(b)] for a, b in p], "k": float(k), "ts": float(ts)}}
    if gains is not None:
        r["k"] = [float(x) for x in gains]
    return r


def coeffs(system):
    k = system["kind"]
    if k == "tf":
        return strip(system["num"]), strip(system["den"])
    if k == "zpk":
        z = [complex(a, b) for a, b in system["z"]]
        p = [complex(a, b) for a, b in system["p"]]
        return list(np.real(np.poly(z)) * float(system["k"])), list(np.real(np.poly(p)))
    A, B, C, D = (dec(system[x]) for x in "ABCD")
    from scipy.signal import ss2tf
    num, den = ss2tf(A, B, C, D)
    return strip(list(num[0])), strip(list(den))


def default_gains(num, den):
    sn = sum(abs(x) for x in num)
    sd = sum(abs(x) for x in den)
    kappa = 1.0 if sn == 0.0 else sd / sn
    g = [0.0] + [float(kappa * 10 ** (-3.0 + 6.0 * j / 199.0)) for j in range(200)]
    return g, kappa


def truth(req):
    num, den = coeffs(req["system"])
    n = len(den) - 1
    num_pad = np.zeros(n + 1)
    num_pad[n + 1 - len(num):] = num
    gains = [float(x) for x in req.get("k", [])] or None
    if gains is None:
        gains, _ = default_gains(num, den)
    cols = []
    for k in gains:
        p = [den[i] + k * num_pad[i] for i in range(n + 1)]
        r = np.roots(p) if n else np.array([])
        r = sorted(r, key=lambda z: (round(float(z.real), 12), round(float(z.imag), 12)))
        cols.append([[float(z.real), float(z.imag)] for z in r])
    return gains, cols, n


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


def success(family, request):
    gains, cols, n = truth(request)
    S.save(family, request, expected={"gains": gains, "roots": cols, "closed_loop_poles": n})


def error(family, request, code):
    S.save(family, request, expected_error=code)


# ---------------------------------------------------------------- successes
success("tf_second_order_k", req_tf([1.0], [1.0, 1.0, 0.0], k=[0.0, 0.5, 1.0, 2.0, 10.0]))
success("tf_third_order_k", req_tf([1.0], [1.0, 3.0, 2.0, 0.0], k=[0.0, 0.5, 1.0, 2.0, 10.0, 100.0]))
success("tf_lead_zero_k", req_tf([1.0, 3.0], [1.0, 2.0, 2.0], k=[0.0, 1.0, 5.0, 20.0]))
success("tf_unstable_k", req_tf([1.0], [1.0, -1.0], k=[0.0, 0.5, 1.0, 2.0]))
success("tf_complex_pair_k", req_tf([1.0, 1.0], [1.0, 2.0, 5.0], k=[0.0, 1.0, 4.0, 16.0]))
success("ss_coupled_k", req_ss([[0.0, 1.0], [-2.0, -3.0]], [[0.0], [1.0]], [[1.0, 0.0]], [[0.0]], k=[0.0, 1.0, 4.0]))
success("zpk_second_k", req_zpk([[-2.0, 0.0]], [[0.0, 0.0], [-1.0, 0.0], [-3.0, 0.0]], 1.0, gains=[0.0, 1.0, 5.0]))
success("discrete_tf_k", req_tf([0.5], [1.0, -1.5, 0.5], ts=0.1, k=[0.0, 0.5, 1.0, 2.0]))
success("static_gain_k", req_tf([2.0], [1.0], k=[0.0, 1.0]))
success("zero_transfer_k", req_tf([0.0], [1.0, 2.0, 3.0], k=[0.0, 1.0, 5.0]))
success("default_gains_third_order", req_tf([1.0], [1.0, 3.0, 2.0, 0.0]))
success("default_gains_scaled", req_tf([1000.0], [1.0, 2.0, 2.0]))
success("k_preserves_order", req_tf([1.0], [1.0, 1.0, 0.0], k=[2.0, 0.0, 1.0]))

# ---------------------------------------------------------------- errors
error("mimo_tf", {"system": {"kind": "tf", "num": [[[1.0], [1.0]], [[1.0], [1.0]]],
                                  "den": [[[1.0, 1.0], [1.0, 1.0]], [[1.0, 1.0], [1.0, 1.0]]], "ts": 0.0}, "k": [0.0, 1.0]}, "E.DOMAIN.MIMO_NOT_SUPPORTED")
error("negative_k", req_tf([1.0], [1.0, 1.0, 0.0], k=[-1.0, 1.0]), "E.VALIDATION.SCHEMA")
error("empty_k", req_tf([1.0], [1.0, 1.0, 0.0], k=[]), "E.VALIDATION.SCHEMA")
error("infinite_pole_gain", req_tf([-1.0, -1.0], [1.0, 2.0], k=[0.5, 1.0]), "E.VALIDATION.RANGE")
error("improper_tf", req_tf([1.0, 0.0], [1.0], k=[0.0, 1.0]), "E.DOMAIN.IMPROPER_SYSTEM")
error("too_many_gains", req_tf([1.0], [1.0, 1.0, 0.0], k=[0.0] * 5001), "E.VALIDATION.SCHEMA")

# ---------------------------------------------------------------- examples
E = f"examples/{OP}"
os.makedirs(E, exist_ok=True)
ex = {
    "request.json": req_tf([1.0], [1.0, 3.0, 2.0, 0.0]),
    "request.k.json": req_tf([1.0], [1.0, 3.0, 2.0, 0.0], k=[0.0, 0.5, 1.0, 2.0, 10.0]),
    "request.discrete.json": req_tf([0.5], [1.0, -1.5, 0.5], ts=0.1, k=[0.0, 0.5, 1.0, 2.0]),
    "request.error.json": req_tf([1.0], [1.0, 1.0, 0.0], k=[-1.0, 1.0]),
}
for name, req in ex.items():
    with open(f"{E}/{name}", "w") as f:
        json.dump(req, f, indent=2, ensure_ascii=False); f.write("\n")
ref = {"note": "numpy roots of den + k*num; default grid 0 + 200 log-spaced [1e-3*kappa, 1e3*kappa]; NOT MATLAB output"}
for name, req in ex.items():
    if name == "request.error.json":
        ref[name] = {"expected_error": "E.VALIDATION.SCHEMA"}
        continue
    gains, cols, n = truth(req)
    ref[name] = {"gains": gains, "roots": cols, "closed_loop_poles": n}
with open(f"{E}/reference.python-control.json", "w") as f:
    json.dump(ref, f, indent=1, ensure_ascii=False); f.write("\n")
parity = """# Parity test spec — control.analysis.rlocus 0.4.0 (AEOI v0.4.65-draft)
operator: control.analysis.rlocus
references:
  - {engine: numpy, version: "%s", role: dev_reference, status: active,
     generator: scripts/golden/gen_golden_rlocus.py, golden_store: "golden/python-control/control.analysis.rlocus/0.4.0/*.json",
     note: "roots of den + k*num; default gain grid 0 + 200 log-spaced [1e-3*kappa, 1e3*kappa]; NOT MATLAB output"}
  - {engine: MATLAB, role: ground_truth, status: planned, note: "[r,k] = rlocus(sys); r columns correspond to gains; adaptive default gains are not reproduced"}
runner: "python3 -I conformance/aeoi_conformance.py run --impl rust/target/release/aeoi-mcp --operators control.analysis.rlocus; cargo test --release -p aeoi-control --test examples"
tolerance_class: T2
compare:
  gains: "exact vector (default grid formula or user k in input order)"
  roots: "c128 [n, m]; column j = roots of den + k[j]*num, sorted by (real, imag); matched to the golden roots with 1e-10 * max(1, kappa_root) relative tolerance"
  residual: "|p(r)| / Σ|p_i||r|^{n−i} ≤ 1e-8 for every returned root (runner recomputes p = den + k*num)"
  infinite_pole: "1 + k*D = 0 (leading coefficient of den + k*num vanishes): E.VALIDATION.RANGE; no infinite root is returned"
conformance_compare:
  recomputed: "runner compares gains, root shape and each column to the golden roots, verifies per-column sorting and recomputes the characteristic residual; no self-reported residual is used for the accuracy verdict"
  equivalence: "roots are unique for a given gain (repeated roots may be arbitrarily ordered within equal real/imag); gains are compared exactly"
case_families:
  - {name: "tf successes", n: 7, note: "second/third order, lead zero, unstable, complex pair, discrete, static gain, zero transfer"}
  - {name: "ss / zpk successes", n: 2, note: "coupled ss and zpk"}
  - {name: "default / scaled gains", n: 2, note: "0 + 200 log-spaced gains around kappa; scaled coefficient kappa"}
  - {name: "k order", n: 1, note: "user k = [2, 0, 1] preserved"}
  - {name: errors, n: 6, expect: "MIMO_NOT_SUPPORTED, SCHEMA ×3 (negative k, empty k, 5001 gains), RANGE (1+kD=0), IMPROPER_SYSTEM"}
pass_rule: "all cases within tolerance; expected-error cases return the same code; every emitted code declared in the manifest; outputs validate against envelope+output schema"
""" % ENV["numpy"]
with open(f"{E}/parity.yaml", "w") as f:
    f.write(parity)
print("rlocus golden:", count["success"], "success +", count["error"], "errors")
