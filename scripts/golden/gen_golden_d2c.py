"""Golden cases for control.lti.d2c (spec v0.4.64, 10.92).

Truth (NOT MATLAB output):
  * the discrete input of every success case is produced from a known continuous system with
    scipy.signal.cont2discrete (zoh / foh / tustin); tustin prewarp uses the c2d formula with
    T_w = 2 tan(w_p ts/2) / w_p;
  * the known continuous system is the reference; zoh/foh/tustin are inverted for A not on
    the negative real axis or at zero (the cases that need that are errors);
  * tustin's negative / zero discrete eigenvalues are exercised with continuous systems
    constructed through the same bilinear formula.
Output tf/zpk coefficients and ss transfer values are checked; ss realizations are compared
by transfer-function values, poles and D (realization-independent), not element-wise.
"""
import hashlib
import json
import os
import platform
import shutil

import numpy as np
from scipy.signal import cont2discrete, ss2tf

OP = "control.lti.d2c"
VER = "0.4.0"
ROOT = f"golden/python-control/{OP}/{VER}"
ENV = {
    "engine": "scipy.signal.cont2discrete (zoh/foh/tustin) + bilinear prewarp formula; known continuous system as reference",
    "scipy": __import__("scipy").__version__,
    "numpy": np.__version__,
    "python": platform.python_version(),
    "note": "NOT MATLAB output; ss realizations compared by transfer-function values / poles / D; tf/zpk by coefficients / roots",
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


def norm_tf(num, den):
    num, den = strip(num), strip(den)
    a0 = den[0]
    return [float(x / a0) for x in num], [float(x / a0) for x in den]


def req_ss(A, B, C, D, ts):
    return {"system": {"kind": "ss", "A": enc(A), "B": enc(B), "C": enc(C), "D": enc(D), "ts": float(ts)}}


def req_tf(num, den, ts):
    return {"system": {"kind": "tf", "num": [float(x) for x in num], "den": [float(x) for x in den], "ts": float(ts)}}


def req_zpk(z, p, k, ts):
    return {"system": {"kind": "zpk", "z": [[float(a), float(b)] for a, b in z],
                       "p": [[float(a), float(b)] for a, b in p], "k": float(k), "ts": float(ts)}}


def tf2ss(num, den):
    num, den = strip(num), strip(den)
    a0 = den[0]
    den = [x / a0 for x in den]
    n = len(den) - 1
    b = [0.0] * (n + 1)
    off = n + 1 - len(num)
    for k, x in enumerate(num):
        b[off + k] = x / a0
    D = np.array([[b[0]]])
    if n == 0:
        return np.zeros((0, 0)), np.zeros((0, 1)), np.zeros((1, 0)), D
    A = np.zeros((n, n))
    A[0, :] = [-den[j + 1] for j in range(n)]
    for i in range(1, n):
        A[i, i - 1] = 1.0
    B = np.zeros((n, 1)); B[0, 0] = 1.0
    C = np.zeros((1, n))
    for j in range(n):
        C[0, j] = b[j + 1] - den[j + 1] * b[0]
    return A, B, C, D


def zpk2tf(z, p, k):
    num = np.atleast_1d(np.real(np.poly(z))) * k
    den = np.atleast_1d(np.real(np.poly(p))) if p else np.array([1.0])
    return norm_tf(num, den)


def tf2zpk(num, den):
    num, den = strip(num), strip(den)
    if len(num) == 1 and num[0] == 0.0:
        return [], list(np.roots(den)), 0.0
    return list(np.roots(num)), list(np.roots(den)), num[0] / den[0]


def tf2ss_block(num, den):
    """Tf (SISO flat or MIMO nested) -> block-diagonal controllable canonical ss."""
    if num and isinstance(num[0], list):
        ny, nu = len(num), len(num[0])
        blocks = [[tf2ss(num[i][j], den[i][j]) for j in range(nu)] for i in range(ny)]
        ns = [blocks[i][j][0].shape[0] for i in range(ny) for j in range(nu)]
        n = sum(ns)
        A = np.zeros((n, n)); B = np.zeros((n, nu)); C = np.zeros((ny, n)); D = np.zeros((ny, nu))
        k = 0
        for i in range(ny):
            for j in range(nu):
                a, b, c, d = blocks[i][j]
                ni = a.shape[0]
                A[k:k + ni, k:k + ni] = a
                if ni:
                    B[k:k + ni, j] = b[:, 0]
                    C[i, k:k + ni] = c[0]
                D[i, j] = d[0, 0]
                k += ni
        return A, B, C, D
    return tf2ss(num, den)


def ss2tf_ref(A, B, C, D, MIMO):
    """ss -> tf (SISO flat lists; MIMO nested lists), per-entry normalized."""
    ny, nu = C.shape[0], B.shape[1]
    if not MIMO and ny == 1 and nu == 1:
        num, den = ss2tf(A, B, C, D)
        n, d = norm_tf(num[0], den)
        return n, d
    nn = [[None] * nu for _ in range(ny)]
    dd = [[None] * nu for _ in range(ny)]
    for j in range(nu):
        num, den = ss2tf(A, B, C, D, input=j)
        for i in range(ny):
            n, d = norm_tf(num[i], den)
            nn[i][j] = n; dd[i][j] = d
    return nn, dd


def ss_ref_json(A, B, C, D):
    return {"kind": "ss", "A": enc(A), "B": enc(B), "C": enc(C), "D": enc(D)}


def tf_ref_json(num, den):
    if num and isinstance(num[0], list):
        return {"kind": "tf", "num": [[[float(x) for x in c] for c in row] for row in num],
                "den": [[[float(x) for x in c] for c in row] for row in den]}
    return {"kind": "tf", "num": [float(x) for x in num], "den": [float(x) for x in den]}


def zpk_ref_json(z, p, k):
    return {"kind": "zpk", "z": [[float(r.real), float(r.imag)] for r in z],
            "p": [[float(r.real), float(r.imag)] for r in p], "k": float(k)}


def c2d_ss(A, B, C, D, ts, method, tw=None):
    if method == "tustin" and tw is not None and abs(tw - ts) > 0:
        alpha = tw / 2.0
        ima = np.eye(A.shape[0]) - alpha * A
        Ad = np.linalg.solve(ima, np.eye(A.shape[0]) + alpha * A)
        Bd = np.linalg.solve(ima, B * tw)
        Cd = np.linalg.solve(ima.T, C.T).T
        Dd = D + 0.5 * C @ Bd
        return Ad, Bd, Cd, Dd
    Ad, Bd, Cd, Dd, _ = cont2discrete((A, B, C, D), ts, method=method)
    return Ad, Bd, Cd, Dd


def c2d_tf(num, den, ts, method, tw=None):
    if method == "tustin" and tw is not None and abs(tw - ts) > 0:
        A, B, C, D = tf2ss(num, den)
        Ad, Bd, Cd, Dd = c2d_ss(A, B, C, D, ts, method, tw)
        out_num, out_den = ss2tf_ref(Ad, Bd, Cd, Dd, False)
        return out_num, out_den
    nd, dd, _ = cont2discrete((np.array(num, dtype=float), np.array(den, dtype=float)), ts, method=method)
    return norm_tf(nd[0] if nd.ndim > 1 else nd, dd[0] if dd.ndim > 1 else dd)


class Saver:
    def __init__(self):
        self.n = 0

    def save(self, family, request, expected=None, expected_error=None, expected_warnings=None):
        case = {"spec": "aeoi/0.4", "operator": OP, "operator_version": VER, "case_family": family,
                "request": request, "reference_env": ENV}
        if expected is not None:
            case["expected"] = expected
        if expected_error is not None:
            case["expected_error"] = expected_error
        if expected_warnings:
            case["expected_warnings"] = expected_warnings
        h = hashlib.sha256(canon(case).encode()).hexdigest()[:12]
        with open(f"{ROOT}/{family}_{h}.json", "w") as f:
            json.dump(case, f, indent=1, ensure_ascii=False, allow_nan=False)
        if expected_error:
            count["error"] += 1
        else:
            count["success"] += 1
        self.n += 1


S = Saver()


def expected(method, tw, system_ref):
    return {"method": method, "effective_ts_for_formula": float(tw), "system_ref": system_ref}


def cont_ref(kind, A, B, C, D, num=None, den=None, z=None, p=None, k=None, out_kind=None, ts=0.0):
    """Return system_ref in out_kind from a continuous reference in `kind`."""
    out_kind = out_kind or kind
    if kind == "zpk":
        z = [complex(a, b) for a, b in z]
        p = [complex(a, b) for a, b in p]
    if kind == "ss":
        base = ("ss", A, B, C, D)
    elif kind == "tf":
        base = ("tf", num, den)
    else:
        base = ("zpk", z, p, k)
    bk, *d = base
    if out_kind == bk:
        if bk == "ss":
            return ss_ref_json(*d)
        if bk == "tf":
            return tf_ref_json(*d)
        return zpk_ref_json(*d)
    if bk == "ss":
        if out_kind == "tf":
            return tf_ref_json(*ss2tf_ref(*d, MIMO=len(d[2]) > 1 or len(d[1].T) > 1))
        n, dn = ss2tf_ref(*d, MIMO=False)
        z, p, k = tf2zpk(n, dn)
        return zpk_ref_json(z, p, k)
    if bk == "tf":
        if out_kind == "ss":
            return ss_ref_json(*tf2ss_block(*d))
        z, p, k = tf2zpk(*d)
        return zpk_ref_json(z, p, k)
    # zpk
    n, dn = zpk2tf(*d)
    if out_kind == "tf":
        return tf_ref_json(n, dn)
    return ss_ref_json(*tf2ss(n, dn))


def ss_success(family, A, B, C, D, ts, method, *, wp=None, out_kind="ss", warns=None):
    tw = 2.0 * np.tan(wp * ts / 2.0) / wp if wp is not None else ts
    Ad, Bd, Cd, Dd = c2d_ss(A, B, C, D, ts, method, tw if method == "tustin" else None)
    request = {"system": {"kind": "ss", "A": enc(Ad), "B": enc(Bd), "C": enc(Cd), "D": enc(Dd), "ts": float(ts)}, "method": method}
    if wp is not None:
        request["prewarp_frequency"] = float(wp)
    if out_kind != "ss":
        request["output_kind"] = out_kind
    ref = cont_ref("ss", A, B, C, D, out_kind=out_kind)
    S.save(family, request, expected=expected(method, tw, ref), expected_warnings=warns)
    return request


def tf_success(family, num, den, ts, method, *, wp=None, out_kind="tf", warns=None):
    tw = 2.0 * np.tan(wp * ts / 2.0) / wp if wp is not None else ts
    nd, dd = c2d_tf(num, den, ts, method, tw if method == "tustin" else None)
    request = {"system": {"kind": "tf", "num": [float(x) for x in nd], "den": [float(x) for x in dd], "ts": float(ts)}, "method": method}
    if wp is not None:
        request["prewarp_frequency"] = float(wp)
    if out_kind != "tf":
        request["output_kind"] = out_kind
    ref = cont_ref("tf", None, None, None, None, num=num, den=den, out_kind=out_kind)
    S.save(family, request, expected=expected(method, tw, ref), expected_warnings=warns)
    return request


def zpk_success(family, z, p, k, ts, method, *, wp=None, out_kind="zpk", warns=None):
    num, den = zpk2tf([complex(a, b) for a, b in z], [complex(a, b) for a, b in p], k)
    tw = 2.0 * np.tan(wp * ts / 2.0) / wp if wp is not None else ts
    nd, dd = c2d_tf(num, den, ts, method, tw if method == "tustin" else None)
    # The discrete input is the zpk form of the discretized continuous system, not the
    # continuous z/p values themselves (those are the reference expected output).
    zd, pd, kd = tf2zpk(nd, dd)
    request = {"system": {"kind": "zpk", "z": [[float(a.real), float(a.imag)] for a in zd],
                          "p": [[float(a.real), float(a.imag)] for a in pd], "k": float(kd), "ts": float(ts)}, "method": method}
    if wp is not None:
        request["prewarp_frequency"] = float(wp)
    if out_kind != "zpk":
        request["output_kind"] = out_kind
    ref = cont_ref("zpk", None, None, None, None, z=z, p=p, k=k, out_kind=out_kind)
    S.save(family, request, expected=expected(method, tw, ref), expected_warnings=warns)
    return request


def error(family, request, code):
    S.save(family, request, expected_error=code)


# ---------------------------------------------------------------- continuous references
A1 = np.array([[-1.0]]); B1 = np.array([[1.0]]); C1 = np.array([[1.0]]); D1 = np.array([[0.0]])
A2 = np.array([[-1.0, 0.5], [-0.5, -2.0]]); B2 = np.array([[1.0], [0.25]]); C2 = np.array([[1.0, 0.0]]); D2 = np.array([[0.1]])
A3 = np.array([[-1.0, 0.0], [0.0, -2.0]]); B3 = np.array([[1.0, 0.0], [0.0, 1.0]]); C3 = np.array([[1.0, 0.0], [1.0, 1.0]]); D3 = np.zeros((2, 2))
A4 = np.array([[-1.0, 2.0], [-2.0, -1.0]]); B4 = np.array([[1.0], [0.0]]); C4 = np.array([[1.0, 1.0]]); D4 = np.array([[0.5]])
A_neg = np.array([[-30.0]]); B_neg = np.array([[20.0]]); C_neg = np.array([[4.0]]); D_neg = np.array([[-2.0]])
A_zero = np.array([[-10.0]]); B_zero = np.array([[15.0]]); C_zero = np.array([[3.0]]); D_zero = np.array([[-1.5]])
A_gain = np.zeros((0, 0)); B_gain = np.zeros((0, 1)); C_gain = np.zeros((1, 0)); D_gain = np.array([[2.5]])

ss_success("ss_zoh_first_order", A1, B1, C1, D1, 0.1, "zoh")
ss_success("ss_zoh_coupled", A2, B2, C2, D2, 0.1, "zoh")
ss_success("ss_zoh_mimo", A3, B3, C3, D3, 0.1, "zoh")
ss_success("ss_foh_first_order", A1, B1, C1, D1, 0.1, "foh")
ss_success("ss_foh_coupled", A2, B2, C2, D2, 0.1, "foh")
ss_success("ss_tustin_coupled", A2, B2, C2, D2, 0.1, "tustin")
ss_success("ss_tustin_mimo", A3, B3, C3, D3, 0.1, "tustin")
ss_success("ss_tustin_prewarp", A2, B2, C2, D2, 0.1, "tustin", wp=3.0)
ss_success("ss_zoh_complex_pair", A4, B4, C4, D4, 0.1, "zoh")
ss_success("ss_static_gain_foh", A_gain, B_gain, C_gain, D_gain, 0.1, "foh")
ss_success("ss_tustin_negative_discrete_eigenvalue", A_neg, B_neg, C_neg, D_neg, 0.2, "tustin")
ss_success("ss_tustin_zero_discrete_eigenvalue", A_zero, B_zero, C_zero, D_zero, 0.2, "tustin")
ss_success("ss_zoh_output_tf", A2, B2, C2, D2, 0.1, "zoh", out_kind="tf")
ss_success("ss_zoh_output_zpk", A2, B2, C2, D2, 0.1, "zoh", out_kind="zpk")

# SISO tf
TF_NUM = [1.0, 2.0]; TF_DEN = [1.0, 3.0, 2.0]
tf_success("tf_zoh", TF_NUM, TF_DEN, 0.1, "zoh")
tf_success("tf_foh", TF_NUM, TF_DEN, 0.1, "foh")
tf_success("tf_tustin", TF_NUM, TF_DEN, 0.1, "tustin")
tf_success("tf_tustin_prewarp", TF_NUM, TF_DEN, 0.1, "tustin", wp=2.0)
tf_success("tf_zoh_output_ss", TF_NUM, TF_DEN, 0.1, "zoh", out_kind="ss")

# SISO zpk
zpk_success("zpk_zoh", [[-3.0, 0.0]], [[-1.0, 0.0], [-2.0, 0.0]], 2.0, 0.1, "zoh")
zpk_success("zpk_tustin", [[-1.0, 2.0], [-1.0, -2.0]], [[-2.0, 0.0], [-3.0, 0.0]], 4.0, 0.1, "tustin")

# MIMO tf
M_NUM = [[[1.0], [1.0]], [[1.0], [1.0]]]
M_DEN = [[[1.0, 1.0], [1.0, 2.0]], [[1.0, 2.0], [1.0, 3.0]]]
def mimo_tf_success(family, out_kind="tf"):
    # per-entry c2d; the known continuous reference is the nested MIMO tf
    nn = [[None, None], [None, None]]; dd = [[None, None], [None, None]]
    for i in range(2):
        for j in range(2):
            nd, d = c2d_tf(M_NUM[i][j], M_DEN[i][j], 0.1, "zoh")
            nn[i][j] = [float(x) for x in nd]; dd[i][j] = [float(x) for x in d]
    request = {"system": {"kind": "tf", "num": nn, "den": dd, "ts": 0.1}, "method": "zoh"}
    if out_kind != "tf":
        request["output_kind"] = out_kind
    ref = cont_ref("tf", None, None, None, None, num=M_NUM, den=M_DEN, out_kind=out_kind)
    warns = ["W.DOMAIN.NONMINIMAL_REALIZATION"] if out_kind == "ss" else None
    S.save(family, request, expected=expected("zoh", 0.1, ref), expected_warnings=warns)

mimo_tf_success("mimo_tf_zoh")
mimo_tf_success("mimo_tf_zoh_output_ss", out_kind="ss")

# ---------------------------------------------------------------- errors
cont = req_ss(A2, B2, C2, D2, 0.0)
# v0.4.68 review: with a small sampling period A_d is close to I and logm returned a complex L (rounding in
# the imaginary part judged against ‖L‖ ≪ ‖A_d‖), so zoh / foh reported E.DOMAIN.NO_REAL_CONTINUOUS_EQUIVALENT.
_Ac = np.array([[-2.3, 1.9, 0.0], [-1.9, -2.3, 0.0], [0.0, 1.0, -0.5]])
_Bc = np.array([[1.0], [0.0], [1.0]]); _Cc = np.array([[1.0, 1.0, 0.0]]); _Dc = np.array([[0.0]])
ss_success("ss_zoh_small_ts", _Ac, _Bc, _Cc, _Dc, 1e-4, "zoh")
ss_success("ss_foh_small_ts", _Ac, _Bc, _Cc, _Dc, 1e-4, "foh")
error("continuous_input", {**cont, "method": "zoh"}, "E.DOMAIN.NOT_DISCRETE")

# a simple discrete system for option/domain errors: Ad = exp(-0.1), Bd = 1-exp(-0.1)
Ad0 = np.exp(-0.1); Bd0 = 1.0 - Ad0
d0 = {"system": {"kind": "ss", "A": enc([[Ad0]]), "B": enc([[Bd0]]), "C": enc([[1.0]]), "D": enc([[0.0]]), "ts": 0.1}}
error("prewarp_with_zoh", {**d0, "method": "zoh", "prewarp_frequency": 1.0}, "E.VALIDATION.OPTION_CONFLICT")
error("prewarp_above_nyquist", {**d0, "method": "tustin", "prewarp_frequency": 40.0}, "E.DOMAIN.ABOVE_NYQUIST")
neg = req_ss([[-0.5]], [[1.0]], [[1.0]], [[0.0]], 0.2)
error("zoh_negative_eigenvalue", {**neg, "method": "zoh"}, "E.DOMAIN.NO_REAL_CONTINUOUS_EQUIVALENT")
error("foh_negative_eigenvalue", {**neg, "method": "foh"}, "E.DOMAIN.NO_REAL_CONTINUOUS_EQUIVALENT")
zero = req_ss([[0.0]], [[1.0]], [[1.0]], [[0.0]], 0.2)
error("zoh_zero_eigenvalue", {**zero, "method": "zoh"}, "E.DOMAIN.NO_REAL_CONTINUOUS_EQUIVALENT")
error("tustin_singular_A_plus_I", {**req_ss([[-1.0]], [[1.0]], [[1.0]], [[0.0]], 0.2), "method": "tustin"}, "E.NUMERICAL.SINGULAR")
mimo = {"system": {"kind": "tf", "num": M_NUM, "den": M_DEN, "ts": 0.1}, "method": "zoh", "output_kind": "zpk"}
error("mimo_zpk_output", mimo, "E.DOMAIN.MIMO_NOT_SUPPORTED")
bigA = -np.eye(201)
error("too_many_states", {**req_ss(bigA, np.ones((201, 1)), np.ones((1, 201)), np.zeros((1, 1)), 0.1), "method": "zoh"}, "E.RESOURCE.INPUT_TOO_LARGE")

# ---------------------------------------------------------------- examples
E = f"examples/{OP}"
os.makedirs(E, exist_ok=True)
ex = {}
def make_example(kind, **kw):
    """Build an example request without adding another golden case."""
    if kind == "ss":
        Ad, Bd, Cd, Dd = c2d_ss(kw["A"], kw["B"], kw["C"], kw["D"], kw["ts"], kw["method"])
        return {"system": {"kind": "ss", "A": enc(Ad), "B": enc(Bd), "C": enc(Cd), "D": enc(Dd), "ts": float(kw["ts"])}, "method": kw["method"]}
    nd, dd = c2d_tf(kw["num"], kw["den"], kw["ts"], kw["method"])
    return {"system": {"kind": "tf", "num": [float(x) for x in nd], "den": [float(x) for x in dd], "ts": float(kw["ts"])}, "method": kw["method"]}
ex["request.json"] = make_example("ss", A=A2, B=B2, C=C2, D=D2, ts=0.1, method="zoh")
ex["request.foh.json"] = make_example("ss", A=A2, B=B2, C=C2, D=D2, ts=0.1, method="foh")
ex["request.tustin.json"] = make_example("ss", A=A2, B=B2, C=C2, D=D2, ts=0.1, method="tustin")
ex["request.tf.json"] = make_example("tf", num=TF_NUM, den=TF_DEN, ts=0.1, method="zoh")
ex["request.error.json"] = {**neg, "method": "zoh"}
for name, req in ex.items():
    with open(f"{E}/{name}", "w") as f:
        json.dump(req, f, indent=2, ensure_ascii=False); f.write("\n")

ref = {"note": "scipy.signal.cont2discrete (zoh/foh/tustin) + bilinear prewarp formula; known continuous system is the reference; NOT MATLAB output"}
# reconstruct expected references from the same continuous systems
ref["request.json"] = expected("zoh", 0.1, cont_ref("ss", A2, B2, C2, D2, out_kind="ss"))
ref["request.foh.json"] = expected("foh", 0.1, cont_ref("ss", A2, B2, C2, D2, out_kind="ss"))
ref["request.tustin.json"] = expected("tustin", 0.1, cont_ref("ss", A2, B2, C2, D2, out_kind="ss"))
ref["request.tf.json"] = expected("zoh", 0.1, cont_ref("tf", None, None, None, None, num=TF_NUM, den=TF_DEN, out_kind="tf"))
ref["request.error.json"] = {"expected_error": "E.DOMAIN.NO_REAL_CONTINUOUS_EQUIVALENT"}
with open(f"{E}/reference.python-control.json", "w") as f:
    json.dump(ref, f, indent=1, ensure_ascii=False); f.write("\n")

parity = """# Parity test spec — control.lti.d2c 0.4.0 (AEOI v0.4.64-draft)
operator: control.lti.d2c
references:
  - {engine: scipy, version: "%s", role: dev_reference, status: active,
     generator: scripts/golden/gen_golden_d2c.py, golden_store: "golden/python-control/control.lti.d2c/0.4.0/*.json",
     note: "discrete systems constructed with cont2discrete; the known continuous system is the reference; NOT MATLAB output"}
  - {engine: MATLAB, role: ground_truth, status: planned, note: "d2c(sys, method): zoh/foh/tustin/matched; zoh/foh add states for negative real / zero A_d"}
runner: "python3 -I conformance/aeoi_conformance.py run --impl rust/target/release/aeoi-mcp --operators control.lti.d2c; cargo test --release -p aeoi-control --test examples"
tolerance_class: T2
compare:
  ss: "transfer-function values at runner-chosen continuous points, poles and D; not element-wise A/B/C (equivalent continuous realizations accepted)"
  tf: "monic coefficients; zpk: zero/pole sets and k"
  inverse: "zoh/foh use the principal real log; tustin uses (A_d+I)^-1; continuous poles map back to the discrete poles by exp(lambda*ts) or the bilinear transform"
  negative: "zoh/foh with zero or negative-real discrete eigenvalues -> E.DOMAIN.NO_REAL_CONTINUOUS_EQUIVALENT; tustin remains valid except A_d+I singular"
conformance_compare:
  recomputed: "runner compares the returned continuous system with the known reference at continuous test points, checks poles/D or coefficients/zeros, checks method and effective_ts_for_formula, and maps returned poles back to the discrete poles"
  equivalence: "equivalent ss realizations accepted; tf/zpk compared by coefficients/roots"
case_families:
  - {name: "ss zoh", n: 5, note: "first order, coupled, MIMO, complex pair, static gain n=0"}
  - {name: "ss foh", n: 4, note: "first order, coupled, static gain"}
  - {name: "ss tustin", n: 7, note: "coupled, MIMO, prewarp, negative discrete eigenvalue, zero discrete eigenvalue"}
  - {name: "ss output_kind", n: 2, note: "tf / zpk output"}
  - {name: "tf", n: 5, note: "zoh/foh/tustin/prewarp, output ss"}
  - {name: "zpk", n: 2, note: "zoh and tustin (complex pair)"}
  - {name: "MIMO tf", n: 2, note: "output tf; output ss with W.DOMAIN.NONMINIMAL_REALIZATION"}
  - {name: errors, n: 9, expect: "NOT_DISCRETE, OPTION_CONFLICT, ABOVE_NYQUIST, NO_REAL_CONTINUOUS_EQUIVALENT ×3, SINGULAR, MIMO_NOT_SUPPORTED, INPUT_TOO_LARGE"}
pass_rule: "all cases within tolerance; expected-error cases return the same code; expected warnings present; every emitted code declared in the manifest; outputs validate against envelope+output schema"
""" % ENV["scipy"]
with open(f"{E}/parity.yaml", "w") as f:
    f.write(parity)

print("d2c golden:", count["success"], "success +", count["error"], "errors")
