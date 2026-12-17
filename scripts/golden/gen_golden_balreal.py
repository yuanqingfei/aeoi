"""Golden cases for control.lti.balreal (spec v0.4.61, 10.90).

Truth:
  * the input LTI is converted with the reference realization (ss as given; SISO tf/zpk
    controllable canonical form, matching tf2ss_siso);
  * stable/unstable modes are split with scipy's ordered real Schur (strict stability:
    Re λ < 0 continuous, |λ| < 1 discrete; boundary modes are unstable);
  * the stable block's controllability/observability Gramians are solved with
    scipy.linalg.solve_continuous_lyapunov / solve_discrete_lyapunov, factored by Cholesky,
    and g = singular values of Lcᵀ Lo (descending);
  * small cases are cross-checked against a 60-digit mpmath Kronecker-system Lyapunov solve;
  * minimality is checked with the same Krylov rank rule as ctrb_obsv.

The reference transformation TL/TR is not unique (state signs and ordering inside equal
Hankel singular values), so the golden stores ss_ref/g_ref and the conformance rule verifies
the similarity, TL·TR = I, the block structure, and the balanced Gramians rather than
element-wise TL/TR. NOT MATLAB output.
"""
import hashlib
import json
import os
import platform
import shutil

import mpmath as mp
import numpy as np
import scipy
import scipy.linalg as la

mp.mp.dps = 60

OP = "control.lti.balreal"
VER = "0.4.0"
ROOT = f"golden/python-control/{OP}/{VER}"
ENV = {
    "engine": "scipy.linalg ordered real Schur + Lyapunov + Cholesky/SVD; 60-digit mpmath Lyapunov cross-check on small cases",
    "scipy": scipy.__version__,
    "numpy": np.__version__,
    "mpmath": mp.__version__,
    "python": platform.python_version(),
    "note": "NOT MATLAB output; TL/TR are not unique (state signs / ordering inside equal Hankel singular values)",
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


def req_ss(A, B, C, D, ts=0.0):
    return {"system": {"kind": "ss", "A": enc(A), "B": enc(B), "C": enc(C), "D": enc(D), "ts": float(ts)}}


def req_tf(num, den, ts=0.0):
    return {"system": {"kind": "tf", "num": [float(x) for x in num], "den": [float(x) for x in den], "ts": float(ts)}}


def req_zpk(z, p, k, ts=0.0):
    return {"system": {"kind": "zpk", "z": [[float(a), float(b)] for a, b in z],
                       "p": [[float(a), float(b)] for a, b in p], "k": float(k), "ts": float(ts)}}


def strip(p):
    p = list(p)
    while len(p) > 1 and p[0] == 0.0:
        p.pop(0)
    return p


def tf2ss(num, den):
    """Controllable canonical form, matching aeoi-core lti::tf2ss_siso."""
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


def to_ss_ref(sys):
    kind = sys["kind"]
    ts = float(sys.get("ts", 0.0))
    if kind == "ss":
        return dec(sys["A"]), dec(sys["B"]), dec(sys["C"]), dec(sys["D"]), ts
    if kind == "tf":
        if sys["num"] and isinstance(sys["num"][0], list):
            raise ValueError("MIMO tf is not used for success goldens")
        return (*tf2ss(sys["num"], sys["den"]), ts)
    if kind == "zpk":
        z = sorted([complex(a, b) for a, b in sys["z"]], key=lambda w: (w.real, w.imag))
        p = sorted([complex(a, b) for a, b in sys["p"]], key=lambda w: (w.real, w.imag))
        num = np.real(np.poly(z)) * float(sys["k"])
        den = np.real(np.poly(p))
        return (*tf2ss(num, den), ts)
    raise ValueError(kind)


def stable_mask(eig, disc):
    if disc:
        return np.abs(eig) < 1.0
    return eig.real < 0.0


def rk(M):
    if M.size == 0:
        return 0
    s = np.linalg.svd(M, compute_uv=False)
    if s.size == 0 or s[0] == 0.0:
        return 0
    tol = max(M.shape) * np.finfo(float).eps * s[0]
    return int(np.sum(s > tol))


def ctrb(A, B):
    n = A.shape[0]
    if n == 0:
        return np.zeros((0, 0))
    blocks, blk = [], B.copy()
    for _ in range(n):
        blocks.append(blk)
        blk = A @ blk
    return np.hstack(blocks)


def minimal_ref(A, B, C):
    n = A.shape[0]
    if n == 0:
        return True
    return rk(ctrb(A, B)) == n and rk(ctrb(A.T, C.T)) == n


def stable_part(A, B, C, disc):
    n = A.shape[0]
    ns = int(np.sum(stable_mask(np.linalg.eigvals(A), disc)))
    if ns == 0:
        return 0, None
    if ns == n:
        return ns, (A, B, C)
    T, Z, sdim = la.schur(A, output="real", sort=lambda x: (abs(x) < 1.0) if disc else (x.real < 0.0))
    assert sdim == ns, (sdim, ns)
    return ns, (T[:ns, :ns], Z[:, :ns].T @ B, C @ Z[:, :ns])


def gramian_g(As, Bs, Cs, disc):
    if disc:
        Wc = la.solve_discrete_lyapunov(As, Bs @ Bs.T)
        Wo = la.solve_discrete_lyapunov(As.T, Cs.T @ Cs)
    else:
        Wc = la.solve_continuous_lyapunov(As, -(Bs @ Bs.T))
        Wo = la.solve_continuous_lyapunov(As.T, -(Cs.T @ Cs))
    Wc, Wo = (Wc + Wc.T) / 2, (Wo + Wo.T) / 2
    Lc, Lo = np.linalg.cholesky(Wc), np.linalg.cholesky(Wo)
    return np.linalg.svd(Lc.T @ Lo, compute_uv=False)


def mp_gramian_g(As, Bs, Cs, disc):
    """60-digit Gramians by solving the Kronecker Lyapunov system; g from eigenvalues of Wc·Wo."""
    n = As.shape[0]
    if n == 0:
        return []
    A = mp.matrix(As.tolist())
    B = mp.matrix(Bs.tolist())
    C = mp.matrix(Cs.tolist())

    def lyap(A_, Q):
        M = mp.zeros(n * n, n * n)
        for i in range(n):
            for j in range(n):
                row = i + n * j
                for k in range(n):
                    for l in range(n):
                        col = k + n * l
                        if disc:
                            M[row, col] += A_[i, k] * A_[j, l]
                            if row == col:
                                M[row, col] -= 1
                        else:
                            if l == j:
                                M[row, col] += A_[i, k]
                            if k == i:
                                M[row, col] += A_[j, l]
        rhs = mp.matrix([-Q[i, j] for j in range(n) for i in range(n)])
        v = mp.lu_solve(M, rhs)
        W = mp.matrix(n, n)
        for j in range(n):
            for i in range(n):
                W[i, j] = v[i + n * j]
        return (W + W.T) / 2

    Wc = lyap(A, B * B.T)
    Wo = lyap(A.T, C.T * C)
    vals, _ = mp.eig(Wc * Wo)
    g = sorted([mp.sqrt(mp.re(v)) for v in vals], reverse=True)
    return [float(x) for x in g]


def rnd(x):
    """JSON-safe Hankel singular value: "Inf" for the unstable/boundary slots."""
    return "Inf" if math_is_inf(x) else float(x)


def math_is_inf(x):
    return isinstance(x, float) and np.isinf(x)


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


def success(family, request, *, kind_note="", cross_check=True, expected_warnings=None):
    sysd = request["system"]
    A, B, C, D, ts = to_ss_ref(sysd)
    disc = ts > 0.0
    n = A.shape[0]
    assert minimal_ref(A, B, C), f"{family}: truth realization is not minimal"
    eig = np.linalg.eigvals(A) if n else np.array([])
    ns = int(np.sum(stable_mask(eig, disc))) if n else 0
    g = []
    xcheck = None
    if ns > 0:
        ns2, part = stable_part(A, B, C, disc)
        assert ns2 == ns
        As, Bs, Cs = part
        g = [float(x) for x in gramian_g(As, Bs, Cs, disc)]
        assert len(g) == ns and all(np.isfinite(g)) and all(x > 0 for x in g)
        assert all(g[i] >= g[i + 1] for i in range(len(g) - 1))
        if cross_check and ns <= 3:
            gm = mp_gramian_g(As, Bs, Cs, disc)
            xcheck = float(max(abs(a - b) / max(abs(b), 1e-300) for a, b in zip(g, gm)))
            assert xcheck <= 1e-10, f"{family}: mpmath cross-check {xcheck:.3e}"
    g_ref = [rnd(x) for x in g] + ["Inf"] * (n - ns)
    warns = []
    if sysd["kind"] in ("tf", "zpk"):
        warns.append("W.DOMAIN.REALIZATION_DEPENDENT")
    if ns < n:
        warns.append("W.DOMAIN.UNSTABLE_SYSTEM")
    if expected_warnings:
        for w in expected_warnings:
            if w not in warns:
                warns.append(w)
    expected = {
        "g_ref": g_ref,
        "stable_count": ns,
        "ss_ref": {"A": enc(A), "B": enc(B), "C": enc(C), "D": enc(D)},
        "note": "g_ref from scipy; TL/TR not unique; consistency checks similarity, TL·TR=I, block diagonal and balanced Gramians; NOT MATLAB output",
    }
    if xcheck is not None:
        expected["mpmath_cross_check_rel"] = xcheck
    if kind_note:
        expected["note"] += "; " + kind_note
    S.save(family, request, expected=expected, expected_warnings=warns or None)


def error(family, request, code, *, check_ss=None):
    if check_ss is not None:
        A, B, C, D, ts = check_ss
        assert not minimal_ref(A, B, C), f"{family}: expected nonminimal truth realization"
    S.save(family, request, expected_error=code)


# ============================================================================================ successes
success("stable_first_order", req_ss([[-1.0]], [[1.0]], [[1.0]], [[0.0]]))
success("stable_coupled_second_order", req_ss([[-2.0, 1.0], [0.0, -3.0]], [[0.0], [1.0]], [[1.0, 0.0]], [[0.0]]))
success("stable_complex_pair", req_ss([[-1.0, 2.0], [-2.0, -1.0]], [[1.0], [0.0]], [[1.0, 1.0]], [[0.5]]))
success("stable_mimo", req_ss([[-2.0, 1.0], [0.0, -3.0]], [[1.0, 0.0], [0.0, 1.0]], [[1.0, 0.0], [1.0, 1.0]], [[0.0, 0.0], [0.0, 0.0]]))
success("stable_discrete_first_order", req_ss([[0.5]], [[1.0]], [[1.0]], [[0.0]], ts=0.1))
success("stable_discrete_mimo", req_ss([[0.5, 0.1], [0.0, 0.25]], [[1.0, 0.0], [0.0, 1.0]], [[1.0, 0.0], [1.0, 1.0]], [[0.0, 0.0], [0.0, 0.0]], ts=0.1))
success("stable_defective_jordan", req_ss([[-1.0, 1.0], [0.0, -1.0]], [[0.0], [1.0]], [[1.0, 0.0]], [[0.0]]))
success("stable_tf_repeated_pole", req_tf([1.0], [1.0, 2.0, 1.0]))
success("stable_zpk", req_zpk([[-3.0, 0.0]], [[-1.0, 0.0], [-2.0, 0.0]], 2.0))
success("stable_tf_leading_zeros", req_tf([0.0, 1.0], [0.0, 1.0, 2.0, 1.0]), expected_warnings=["W.VALIDATION.LEADING_ZEROS_STRIPPED"])
success("static_gain_tf", req_tf([5.0], [1.0]))
success("mixed_diagonal", req_ss([[-2.0, 0.0], [0.0, 1.0]], [[1.0], [1.0]], [[1.0, 1.0]], [[0.0]]))
success("mixed_coupled", req_ss([[-0.5, 1.0], [1.0, -0.5]], [[1.0], [0.0]], [[1.0, 0.0]], [[0.0]]))
success("mixed_complex_plus_unstable", req_ss([[-1.0, 2.0, 0.0], [-2.0, -1.0, 0.0], [0.0, 0.0, 1.0]], [[1.0], [0.0], [1.0]], [[1.0, 0.0, 1.0]], [[0.0]]))
success("all_unstable", req_ss([[1.0, 2.0], [0.0, 1.0]], [[0.0], [1.0]], [[1.0, 0.0]], [[0.0]]))
success("boundary_continuous_zero", req_ss([[-1.0, 0.0], [0.0, 0.0]], [[1.0], [1.0]], [[1.0, 1.0]], [[0.0]]))
success("boundary_discrete_unit_circle", req_ss([[0.5, 0.0], [0.0, 1.0]], [[1.0], [1.0]], [[1.0, 1.0]], [[0.0]], ts=0.1))
success("unstable_tf", req_tf([1.0], [1.0, -1.0]))

# ============================================================================================ errors
# v0.4.68 review: minimality was decided from the Krylov-matrix rank, which is not scale invariant: A·1e8
# of a minimal system was reported as E.DOMAIN.NONMINIMAL_REALIZATION. Reference from the unscaled system:
# for A·s the Gramians scale by 1/s, so g(A·s) = g(A)/s.
def success_time_scaled(family, A, B, C, s):
    A, B, C = (np.asarray(x, float) for x in (A, B, C))
    assert minimal_ref(A, B, C)
    g = [float(x) for x in gramian_g(A, B, C, False)]
    gm = mp_gramian_g(A, B, C, False)
    xcheck = float(max(abs(a - b) / max(abs(b), 1e-300) for a, b in zip(g, gm)))
    assert xcheck <= 1e-10, xcheck
    D = np.zeros((C.shape[0], B.shape[1]))
    request = req_ss(A * s, B, C, D)
    expected = {"g_ref": [rnd(x / s) for x in g], "stable_count": A.shape[0],
                "ss_ref": {"A": enc(A * s), "B": enc(B), "C": enc(C), "D": enc(D)},
                "mpmath_cross_check_rel": xcheck,
                "note": f"g_ref = g(A)/s from the unscaled system (s = {s:g}); TL/TR not unique; NOT MATLAB output"}
    S.save(family, request, expected=expected)


success_time_scaled("time_scaled_1e8", [[-2.0, 1.0, 0.0], [0.0, -3.0, 1.0], [0.5, 0.0, -1.0]],
                    [[0.0], [1.0], [1.0]], [[1.0, 0.0, 1.0]], 1e8)
success_time_scaled("time_scaled_1e-8", [[-2.0, 1.0, 0.0], [0.0, -3.0, 1.0], [0.5, 0.0, -1.0]],
                    [[0.0], [1.0], [1.0]], [[1.0, 0.0, 1.0]], 1e-8)
error("nonminimal_ss", req_ss([[-1.0, 0.0], [0.0, -2.0]], [[1.0], [0.0]], [[1.0, 0.0]], [[0.0]]),
      "E.DOMAIN.NONMINIMAL_REALIZATION",
      check_ss=to_ss_ref(req_ss([[-1.0, 0.0], [0.0, -2.0]], [[1.0], [0.0]], [[1.0, 0.0]], [[0.0]])["system"]))
error("nonminimal_tf_cancellation", req_tf([1.0, 3.0], [1.0, 4.0, 3.0]),
      "E.DOMAIN.NONMINIMAL_REALIZATION",
      check_ss=to_ss_ref(req_tf([1.0, 3.0], [1.0, 4.0, 3.0])["system"]))
error("improper_tf", req_tf([1.0, 0.0], [1.0]), "E.DOMAIN.IMPROPER_SYSTEM")
error("missing_system", {}, "E.VALIDATION.SCHEMA")
error("A_not_square", {"system": {"kind": "ss", "A": {"dtype": "f64", "shape": [2, 3], "data": [1.0, 0.0, 0.0, 0.0, 1.0, 0.0]},
                                     "B": enc([[1.0], [0.0]]), "C": enc([[1.0, 0.0]]), "D": enc([[0.0]]), "ts": 0.0}},
      "E.VALIDATION.SHAPE")
big = -np.eye(101)
error("too_many_states", req_ss(big, np.ones((101, 1)), np.ones((1, 101)), np.zeros((1, 1))), "E.RESOURCE.INPUT_TOO_LARGE")

# ============================================================================================ examples
E = f"examples/{OP}"
os.makedirs(E, exist_ok=True)
ex = {
    "request.json": req_ss([[-2.0, 1.0], [0.0, -3.0]], [[0.0], [1.0]], [[1.0, 0.0]], [[0.0]]),
    "request.unstable.json": req_ss([[-0.5, 1.0], [1.0, -0.5]], [[1.0], [0.0]], [[1.0, 0.0]], [[0.0]]),
    "request.discrete.json": req_ss([[0.5, 0.1], [0.0, 0.25]], [[1.0, 0.0], [0.0, 1.0]], [[1.0, 0.0], [1.0, 1.0]], [[0.0, 0.0], [0.0, 0.0]], ts=0.1),
    "request.tf.json": req_tf([1.0], [1.0, 2.0, 1.0]),
    "request.error.json": req_ss([[-1.0, 0.0], [0.0, -2.0]], [[1.0], [0.0]], [[1.0, 0.0]], [[0.0]]),
}
for name, req in ex.items():
    with open(f"{E}/{name}", "w") as f:
        json.dump(req, f, indent=2, ensure_ascii=False)
        f.write("\n")

ref = {"note": "scipy ordered real Schur + Lyapunov + Cholesky/SVD, with 60-digit mpmath cross-check; g_ref only (TL/TR not unique); NOT MATLAB output"}
for name in ("request.json", "request.unstable.json", "request.discrete.json", "request.tf.json"):
    A, B, C, D, ts = to_ss_ref(ex[name]["system"])
    disc = ts > 0.0
    ns = int(np.sum(stable_mask(np.linalg.eigvals(A), disc)))
    g = []
    if ns > 0:
        ns2, (As, Bs, Cs) = stable_part(A, B, C, disc)
        assert ns2 == ns
        g = [float(x) for x in gramian_g(As, Bs, Cs, disc)]
        gm = mp_gramian_g(As, Bs, Cs, disc)
        assert max(abs(a - b) / max(abs(b), 1e-300) for a, b in zip(g, gm)) <= 1e-10
    ref[name] = {"g_ref": [rnd(x) for x in g] + ["Inf"] * (A.shape[0] - ns), "stable_count": ns}
ref["request.error.json"] = {"expected_error": "E.DOMAIN.NONMINIMAL_REALIZATION"}
with open(f"{E}/reference.python-control.json", "w") as f:
    json.dump(ref, f, indent=1, ensure_ascii=False)
    f.write("\n")

print("balreal golden:", count["success"], "success +", count["error"], "errors")
