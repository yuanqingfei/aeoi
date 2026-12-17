"""Golden cases for control.lti.minreal (spec v0.4.64, 10.91).

Truth (NOT MATLAB output):
  * ss: orthogonal Kalman decomposition via numpy SVD of the controllability matrix and the
    observability matrix of the reachable part; relative rank threshold tol * sigma_max;
    minimal poles are the eigenvalues of the controllable-and-observable block;
  * SISO tf/zpk: root matching with the relative tolerance tol * max(1, |p|, |z|); the
    remaining numerator/denominator or zero-pole-gain are the reference minimal system;
  * MIMO tf: the block-diagonal controllable canonical realization (the same realization the
    implementation uses) is minimized by the same SVD reference; the golden also stores its
    ss_ref so the conformance runner can check U * A * U^T.
U is not unique (orthogonal basis / state order); golden stores removed, the minimal
dimension, the minimal poles, and the SISO reference system, not a reference U.
"""
import hashlib
import json
import os
import platform
import shutil

import numpy as np

OP = "control.lti.minreal"
VER = "0.4.0"
ROOT = f"golden/python-control/{OP}/{VER}"
ENV = {
    "engine": "numpy SVD Kalman decomposition + root matching; python-control minimal_realization cross-check for SISO tf where available",
    "numpy": np.__version__,
    "scipy": __import__("scipy").__version__,
    "python": platform.python_version(),
    "note": "NOT MATLAB output; U is not unique; golden stores removed / minimal dimension / minimal poles / SISO system_ref",
}
DEFAULT_TOL = float(np.sqrt(np.finfo(float).eps))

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


def req_ss(A, B, C, D, ts=0.0):
    return {"system": {"kind": "ss", "A": enc(A), "B": enc(B), "C": enc(C), "D": enc(D), "ts": float(ts)}}


def req_tf(num, den, ts=0.0):
    return {"system": {"kind": "tf", "num": [float(x) for x in num], "den": [float(x) for x in den], "ts": float(ts)}}


def req_tf_mimo(num, den, ts=0.0):
    """num/den: [ny][nu][coefficients] lists."""
    return {"system": {"kind": "tf",
                       "num": [[[float(x) for x in c] for c in row] for row in num],
                       "den": [[[float(x) for x in c] for c in row] for row in den],
                       "ts": float(ts)}}


def req_zpk(z, p, k, ts=0.0):
    return {"system": {"kind": "zpk", "z": [[float(a), float(b)] for a, b in z],
                       "p": [[float(a), float(b)] for a, b in p], "k": float(k), "ts": float(ts)}}


def strip(p):
    p = list(p)
    while len(p) > 1 and p[0] == 0.0:
        p.pop(0)
    return p


def norm_tf(num, den):
    num, den = strip(num), strip(den)
    a0 = den[0]
    return [float(x / a0) for x in num], [float(x / a0) for x in den]


def tf2ss(num, den):
    """Controllable canonical form matching aeoi-core lti::tf2ss_siso."""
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
    B = np.zeros((n, 1))
    B[0, 0] = 1.0
    C = np.zeros((1, n))
    for j in range(n):
        C[0, j] = b[j + 1] - den[j + 1] * b[0]
    return A, B, C, D


def ss_from_sys(sys):
    """Reference realization for any LtiSystem: ss given; SISO tf/zpk canonical; MIMO tf block diagonal."""
    kind = sys["kind"]
    ts = float(sys.get("ts", 0.0))
    if kind == "ss":
        return dec(sys["A"]), dec(sys["B"]), dec(sys["C"]), dec(sys["D"]), ts
    if kind == "zpk":
        z = [complex(a, b) for a, b in sys["z"]]
        p = [complex(a, b) for a, b in sys["p"]]
        num = np.real(np.poly(z)) * float(sys["k"])
        den = np.real(np.poly(p))
        return (*tf2ss(num, den), ts)
    if kind == "tf":
        num, den = sys["num"], sys["den"]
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
            return A, B, C, D, ts
        return (*tf2ss(num, den), ts)
    raise ValueError(kind)


def ctrb(A, B):
    n = A.shape[0]
    if n == 0:
        return np.zeros((0, B.shape[1] * 0))
    blocks, blk = [], B.copy()
    for _ in range(n):
        blocks.append(blk)
        blk = A @ blk
    return np.hstack(blocks)


def rank_basis(M, tol):
    if M.size == 0:
        return np.eye(M.shape[0]), 0
    U, s, _ = np.linalg.svd(M, full_matrices=True)
    if s.size == 0 or s[0] == 0.0:
        return U, 0
    return U, int(np.sum(s > tol * s[0]))


def minimal_ref(A, B, C, tol):
    n = A.shape[0]
    if n == 0:
        return 0, []
    uc, rc = rank_basis(ctrb(A, B), tol)
    if rc == 0:
        return 0, []
    ar = uc[:, :rc].T @ A @ uc[:, :rc]
    br = uc[:, :rc].T @ B
    cr = C @ uc[:, :rc]
    uo, ro = rank_basis(ctrb(ar.T, cr.T), tol)
    am = uo[:, :ro].T @ ar @ uo[:, :ro]
    poles = np.linalg.eigvals(am) if ro else np.array([])
    return ro, sorted(poles, key=lambda z: (round(z.real, 9), round(z.imag, 9)))


def tf_zpk_ref(kind, sys, tol):
    ts = float(sys.get("ts", 0.0))
    if kind == "zpk":
        z = [complex(a, b) for a, b in sys["z"]]
        p = [complex(a, b) for a, b in sys["p"]]
        k = float(sys["k"])
    else:
        num, den = strip(sys["num"]), strip(sys["den"])
        if len(num) == 1 and num[0] == 0.0:
            z, p, k = [], np.roots(den).tolist(), 0.0
        else:
            z, p, k = np.roots(num).tolist(), np.roots(den).tolist(), num[0] / den[0]
    orig_p = len(p)
    if k == 0.0:
        if kind == "tf":
            return {"kind": "tf", "num": [0.0], "den": [1.0]}, orig_p
        return {"kind": "zpk", "z": [], "p": [], "k": 0.0}, orig_p
    uz = [False] * len(z); up = [False] * len(p)
    removed = 0
    for i, zi in enumerate(z):
        if uz[i]:
            continue
        best = None
        for j, pj in enumerate(p):
            if up[j]:
                continue
            d = abs(zi - pj)
            if d <= tol * max(1.0, abs(zi), abs(pj)) and (best is None or d < best[0]):
                best = (d, j)
        if best is not None:
            uz[i] = True; up[best[1]] = True; removed += 1
    zr = [z[i] for i in range(len(z)) if not uz[i]]
    pr = [p[i] for i in range(len(p)) if not up[i]]
    if kind == "tf":
        num = np.atleast_1d(np.real(np.poly(zr))) * k
        den = np.atleast_1d(np.real(np.poly(pr))) if pr else np.array([1.0])
        n, d = norm_tf(num, den)
        return {"kind": "tf", "num": n, "den": d}, removed
    def pairs(rs):
        return [[float(r.real), float(r.imag)] for r in rs]
    return {"kind": "zpk", "z": pairs(zr), "p": pairs(pr), "k": float(k)}, removed


def poles_json(poles):
    return [[float(z.real), float(z.imag)] for z in poles]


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


def ss_success(family, request, *, tol=DEFAULT_TOL, warns=None):
    sys = request["system"]
    if tol != DEFAULT_TOL:
        request = {**request, "tol": tol}
    A, B, C, D, ts = ss_from_sys(sys)
    ro, poles = minimal_ref(A, B, C, tol)
    expected = {"kind": "ss", "removed": int(A.shape[0] - ro), "minimal_dimension": int(ro),
                "poles": poles_json(poles), "tolerance": tol, "u": "matrix"}
    if sys["kind"] == "tf" and sys["num"] and isinstance(sys["num"][0], list):
        expected["ss_ref"] = {"kind": "ss", "A": enc(A), "B": enc(B), "C": enc(C), "D": enc(D)}
    S.save(family, request, expected=expected, expected_warnings=warns)


def siso_success(family, kind, request, *, tol=DEFAULT_TOL, warns=None):
    if tol != DEFAULT_TOL:
        request = {**request, "tol": tol}
    ref, removed = tf_zpk_ref(kind, request["system"], tol)
    expected = {"kind": kind, "removed": int(removed), "tolerance": tol, "u": "null", "system_ref": ref}
    S.save(family, request, expected=expected, expected_warnings=warns)


def error(family, request, code):
    S.save(family, request, expected_error=code)


# ---------------------------------------------------------------- ss successes
ss_success("ss_minimal_first_order", req_ss([[-1.0]], [[1.0]], [[1.0]], [[0.0]]))
ss_success("ss_minimal_coupled", req_ss([[-2.0, 1.0], [0.0, -3.0]], [[0.0], [1.0]], [[1.0, 0.0]], [[0.0]]))
ss_success("ss_uncontrollable", req_ss([[-1.0, 0.0], [0.0, -2.0]], [[1.0], [0.0]], [[1.0, 0.0]], [[0.0]]))
ss_success("ss_unobservable", req_ss([[-1.0, 0.0], [0.0, -2.0]], [[1.0], [1.0]], [[1.0, 0.0]], [[0.0]]))
ss_success("ss_both_unreachable_unobservable", req_ss([[-1.0, 0.0, 0.0], [0.0, -2.0, 0.0], [0.0, 0.0, -3.0]],
                                                      [[1.0], [1.0], [0.0]], [[1.0, 0.0, 1.0]], [[0.0]]))
ss_success("ss_mimo", req_ss([[-1.0, 0.0, 0.0, 0.0], [0.0, -2.0, 0.0, 0.0], [0.0, 0.0, -3.0, 0.0], [0.0, 0.0, 0.0, -4.0]],
                             [[1.0, 0.0], [0.0, 1.0], [0.0, 0.0], [0.0, 0.0]],
                             [[1.0, 0.0, 0.0, 0.0], [0.0, 1.0, 0.0, 0.0]], [[0.0, 0.0], [0.0, 0.0]]))
ss_success("ss_complex_pair_plus_unreachable", req_ss([[-1.0, 0.0, 0.0, 0.0], [0.0, -2.0, 1.0, 0.0], [0.0, -1.0, -2.0, 0.0], [0.0, 0.0, 0.0, -3.0]],
                                                      [[1.0], [0.0], [1.0], [0.0]], [[1.0, 0.0, 1.0, 0.0]], [[0.0]]))
ss_success("ss_defective_jordan_minimal", req_ss([[-1.0, 1.0], [0.0, -1.0]], [[0.0], [1.0]], [[1.0, 0.0]], [[0.0]]))
ss_success("ss_discrete_unreachable", req_ss([[0.5, 0.0], [0.0, 0.25]], [[1.0], [0.0]], [[1.0, 0.0]], [[0.0]], ts=0.1))
ss_success("ss_near_default_removed", req_ss([[-1.0, 0.0], [0.0, -2.0]], [[1.0], [1e-10]], [[1.0, 1.0]], [[0.0]]))
ss_success("ss_near_keep_with_small_tol", req_ss([[-1.0, 0.0], [0.0, -2.0]], [[1.0], [1e-10]], [[1.0, 1.0]], [[0.0]]), tol=1e-12)
ss_success("ss_zero_system", req_ss([[-1.0, 0.0], [0.0, -2.0]], [[0.0], [0.0]], [[0.0, 0.0]], [[0.0]]))
ss_success("ss_static_gain", req_ss(np.zeros((0, 0)), np.zeros((0, 1)), np.zeros((1, 0)), [[5.0]]))

# ---------------------------------------------------------------- tf successes
tf_common = req_tf([1.0, 2.0], [1.0, 3.0, 2.0])
siso_success("tf_common_real", "tf", tf_common)
siso_success("tf_common_repeated", "tf", req_tf([1.0, 2.0], [1.0, 4.0, 5.0, 2.0]))
siso_success("tf_common_complex", "tf", req_tf(list(np.real(np.poly([-1 + 2j, -1 - 2j, -2.0]))),
                                              list(np.real(np.poly([-1 + 2j, -1 - 2j, -3.0])))))
siso_success("tf_no_common", "tf", req_tf([1.0, 4.0], [1.0, 2.0]))
siso_success("tf_near_default_kept", "tf", req_tf(list(np.real(np.poly([-0.5, -2.0]))), list(np.real(np.poly([-0.5 - 1e-5, -1.0])))))
siso_success("tf_near_custom_tol_cancelled", "tf", req_tf(list(np.real(np.poly([-0.5, -2.0]))), list(np.real(np.poly([-0.5 - 1e-5, -1.0])))), tol=1e-4)
siso_success("tf_zero_numerator", "tf", req_tf([0.0], [1.0, 2.0, 1.0]))
siso_success("tf_leading_zeros", "tf", req_tf([0.0, 1.0, 2.0], [0.0, 1.0, 3.0, 2.0]), warns=["W.VALIDATION.LEADING_ZEROS_STRIPPED"])
siso_success("tf_discrete_common", "tf", req_tf([1.0, -0.5], [1.0, -1.5, 0.5], ts=0.1))

# ---------------------------------------------------------------- zpk successes
siso_success("zpk_common", "zpk", req_zpk([[-2.0, 0.0], [-5.0, 0.0]], [[-2.0, 0.0], [-1.0, 0.0]], 3.0))
siso_success("zpk_common_complex", "zpk", req_zpk([[-1.0, 2.0], [-1.0, -2.0], [-2.0, 0.0]], [[-1.0, 2.0], [-1.0, -2.0], [-3.0, 0.0]], 1.5))
siso_success("zpk_zero_gain", "zpk", req_zpk([[-2.0, 0.0]], [[-1.0, 0.0], [-2.0, 0.0]], 0.0))
siso_success("zpk_discrete_common", "zpk", req_zpk([[0.5, 0.0], [-2.0, 0.0]], [[0.5, 0.0], [-1.0, 0.0]], 2.0, ts=0.1))

# ---------------------------------------------------------------- MIMO tf -> ss
mimo_all = req_tf_mimo([[[1.0], [1.0]], [[1.0], [1.0]]], [[[1.0, 1.0], [1.0, 1.0]], [[1.0, 1.0], [1.0, 1.0]]])
ss_success("mimo_tf_all_same", mimo_all, warns=["W.DOMAIN.REALIZATION_DEPENDENT"])
ss_success("mimo_tf_rank2", req_tf_mimo([[[1.0], [1.0]], [[1.0], [1.0]]], [[[1.0, 1.0], [1.0, 2.0]], [[1.0, 2.0], [1.0, 3.0]]]), warns=["W.DOMAIN.REALIZATION_DEPENDENT"])

# ---------------------------------------------------------------- errors
# v0.4.68 review: the Kalman decomposition from the SVD of the Krylov matrix [B AB … A^(n−1)B] is not scale
# invariant (A·1e8 lost two genuine states; a random 40-state minimal system was cut to 4). The reference here
# is computed on the unscaled system (whose Krylov ranks are well determined) and the poles scaled by s:
# multiplying A by s changes neither controllability nor observability.
def ss_success_time_scaled(family, A, B, C, D, s):
    A, B, C, D = (np.asarray(x, float) for x in (A, B, C, D))
    ro, poles = minimal_ref(A, B, C, DEFAULT_TOL)
    request = req_ss(A * s, B, C, D)
    expected = {"kind": "ss", "removed": int(A.shape[0] - ro), "minimal_dimension": int(ro),
                "poles": poles_json([z * s for z in poles]), "tolerance": DEFAULT_TOL, "u": "matrix",
                "note": f"reference from the unscaled system (A/{s:g}); poles scaled by {s:g}"}
    S.save(family, request, expected=expected)


_A5 = np.array([[-1.0, 0.3, 0.0, 0.0, 0.0], [0.0, -2.0, 0.5, 0.0, 0.0], [0.0, 0.0, -3.0, 0.0, 0.0],
                [0.0, 0.0, 0.0, -1.5, 0.0], [0.0, 0.0, 0.0, 0.0, -2.5]])
_B5 = np.array([[0.0], [0.0], [1.0], [0.0], [1.0]])
_C5 = np.array([[1.0, 0.0, 0.0, 1.0, 0.0]])
_Q5 = np.linalg.qr(np.array([[1.0, 2.0, 0.0, 1.0, -1.0], [0.0, 1.0, 1.0, -2.0, 1.0], [2.0, 0.0, 1.0, 1.0, 0.0],
                              [1.0, -1.0, 0.0, 1.0, 2.0], [0.0, 1.0, -1.0, 0.0, 1.0]]))[0]
ss_success_time_scaled("ss_time_scaled_1e8", _Q5 @ _A5 @ _Q5.T, _Q5 @ _B5, _C5 @ _Q5.T, [[0.0]], 1e8)
ss_success_time_scaled("ss_time_scaled_1e-8", _Q5 @ _A5 @ _Q5.T, _Q5 @ _B5, _C5 @ _Q5.T, [[0.0]], 1e-8)
error("improper_tf", req_tf([1.0, 0.0], [1.0]), "E.DOMAIN.IMPROPER_SYSTEM")
error("missing_system", {}, "E.VALIDATION.SCHEMA")
error("A_not_square", {"system": {"kind": "ss", "A": {"dtype": "f64", "shape": [2, 3], "data": [1.0, 0.0, 0.0, 0.0, 1.0, 0.0]},
                                  "B": enc([[1.0], [0.0]]), "C": enc([[1.0, 0.0]]), "D": enc([[0.0]]), "ts": 0.0}}, "E.VALIDATION.SHAPE")
big = -np.eye(101)
error("too_many_states", req_ss(big, np.ones((101, 1)), np.ones((1, 101)), np.zeros((1, 1))), "E.RESOURCE.INPUT_TOO_LARGE")
error("tol_zero", {**req_tf([1.0, 2.0], [1.0, 3.0, 2.0]), "tol": 0.0}, "E.VALIDATION.SCHEMA")

# ---------------------------------------------------------------- examples
E = f"examples/{OP}"
os.makedirs(E, exist_ok=True)
ex = {
    "request.json": req_ss([[-1.0, 0.0, 0.0], [0.0, -2.0, 0.0], [0.0, 0.0, -3.0]], [[1.0], [1.0], [0.0]], [[1.0, 0.0, 1.0]], [[0.0]]),
    "request.tf.json": tf_common,
    "request.mimo_tf.json": mimo_all,
    "request.tol.json": {**req_tf(list(np.real(np.poly([-0.5, -2.0]))), list(np.real(np.poly([-0.5 - 1e-5, -1.0])))), "tol": 1e-4},
    "request.error.json": req_tf([1.0, 0.0], [1.0]),
}
for name, req in ex.items():
    with open(f"{E}/{name}", "w") as f:
        json.dump(req, f, indent=2, ensure_ascii=False)
        f.write("\n")

ref = {"note": "numpy SVD Kalman decomposition / root matching reference; NOT MATLAB output; U is not unique; golden stores removed / minimal dimension / minimal poles / SISO system_ref"}
for name, req in ex.items():
    if name == "request.error.json":
        ref[name] = {"expected_error": "E.DOMAIN.IMPROPER_SYSTEM"}
        continue
    sys = req["system"]
    tol = float(req.get("tol", DEFAULT_TOL))
    if sys["kind"] == "ss":
        A, B, C, D, ts = ss_from_sys(sys)
        ro, poles = minimal_ref(A, B, C, tol)
        ref[name] = {"kind": "ss", "removed": int(A.shape[0] - ro), "minimal_dimension": int(ro), "poles": poles_json(poles), "tolerance": tol}
    elif sys["kind"] == "tf" and sys["num"] and isinstance(sys["num"][0], list):
        A, B, C, D, ts = ss_from_sys(sys)
        ro, poles = minimal_ref(A, B, C, tol)
        ref[name] = {"kind": "ss", "removed": int(A.shape[0] - ro), "minimal_dimension": int(ro), "poles": poles_json(poles), "tolerance": tol}
    else:
        k = "zpk" if sys["kind"] == "zpk" else "tf"
        r, removed = tf_zpk_ref(k, sys, tol)
        ref[name] = {"kind": k, "removed": int(removed), "tolerance": tol, "system_ref": r}
with open(f"{E}/reference.python-control.json", "w") as f:
    json.dump(ref, f, indent=1, ensure_ascii=False)
    f.write("\n")

parity = """# Parity test spec — control.lti.minreal 0.4.0 (AEOI v0.4.64-draft)
operator: control.lti.minreal
references:
  - {engine: numpy, version: "%s", role: dev_reference, status: active,
     generator: scripts/golden/gen_golden_minreal.py, golden_store: "golden/python-control/control.lti.minreal/0.4.0/*.json",
     note: "SVD Kalman decomposition (relative rank tol·σ_max) and root matching (relative tol); NOT MATLAB output"}
  - {engine: python-control, role: cross_check, status: active,
     note: "SISO tf: python-control minimal_realization/minreal agrees on the minimal order where slycot is not required"}
  - {engine: MATLAB, role: ground_truth, status: planned, note: "minreal(sys,tol): ss Kalman decomposition, SISO tf/zpk cancellation, [msys,U]"}
runner: "python3 -I conformance/aeoi_conformance.py run --impl rust/target/release/aeoi-mcp --operators control.lti.minreal; cargo test --release -p aeoi-control --test examples"
tolerance_class: T2
compare:
  removed: "exact integer: states removed (ss / MIMO tf) or pole-zero pairs cancelled (tf/zpk); zero numerator removes all denominator poles"
  minimal: "ss: ctrb/obsv SVD rank full under tol·σ_max; tf/zpk: no pair within tol·max(1,|p|,|z|); MIMO tf→ss"
  response: "max|ΔG|/max|G| at 9 runner-chosen points on the imaginary axis / unit circle ≤ max(1e-8, 10·tol)"
  U: "ss / MIMO tf: n×n orthogonal; (U·A·Uᵀ, U·B, C·Uᵀ) has the minimal block first; tf/zpk: null"
  system_ref: "SISO tf/zpk: output coefficients / zeros-poles-gain agree with the reference minimal system; ss realization is not unique"
conformance_compare:
  recomputed: "runner recomputes response, poles, minimality (ctrb/obsv SVD), U orthogonality and the U similarity relation from the returned system; no self-reported check is used"
  equivalence: "different orthogonal U / state order or equivalent ss realizations are accepted; removed, minimal dimension, poles and response are checked"
case_families:
  - {name: "ss successes", n: 13, note: "minimal, unreachable, unobservable, both, MIMO, complex pair + unreachable, defective Jordan, discrete, near-uncontrollable default/custom tol, zero system, static gain"}
  - {name: "tf successes", n: 9, note: "real / repeated / complex common factors, no common, near cancel default/custom tol, zero numerator, leading zeros, discrete"}
  - {name: "zpk successes", n: 4, note: "real / complex common factors, zero gain, discrete"}
  - {name: "MIMO tf→ss successes", n: 2, note: "all-same and rank-2 2×2 tf; W.DOMAIN.REALIZATION_DEPENDENT"}
  - {name: errors, n: 5, expect: "IMPROPER_SYSTEM, SCHEMA missing system, SHAPE A not square, INPUT_TOO_LARGE n=101, SCHEMA tol=0"}
pass_rule: "all cases within tolerance; expected-error cases return the same code; expected warnings present; every emitted code declared in the manifest; outputs validate against envelope+output schema"
""" % ENV["numpy"]
with open(f"{E}/parity.yaml", "w") as f:
    f.write(parity)

print("minreal golden:", count["success"], "success +", count["error"], "errors")
