"""Golden cases for control.math.care, control.math.dare and control.design.kalman (spec v0.4.31, 10.47 – 10.49).

References: python-control 0.10.2 (care / dare / lqe / dlqe, method="scipy") and scipy.linalg
(solve_continuous_are / solve_discrete_are; the Kalman cases with a cross covariance Nn use scipy on the dual problem,
which python-control's lqe/dlqe do not support). THESE ARE python-control / scipy REFERENCES, NOT MATLAB OUTPUTS.

Every reference solution is VALIDATED before it is stored (v0.4.31 finding): with an indefinite Q, scipy returns
without error a matrix that is not the stabilizing solution (closed loop unstable, or residual O(1)); such cases are
kept only as error cases when the true answer is known to be "no stabilizing solution". Scalar cases have closed
forms, cross-checked at 50 digits with mpmath (AGENTS rule 6).
Golden store: golden/python-control/<op>/0.4.0 (V-3). Matrices row-major.
"""
import hashlib, json, os, platform, shutil
import numpy as np, scipy, scipy.linalg as sla, control as ct
import mpmath as mp

mp.mp.dps = 50
SEED = 20261129
rng = np.random.default_rng(SEED)
VER = "0.4.0"
ENV = {"engine": "python-control", "python_control": ct.__version__, "scipy": scipy.__version__, "numpy": np.__version__, "mpmath": mp.__version__,
       "python": platform.python_version(), "slycot": False, "seed": SEED,
       "note": "python-control/scipy reference values (validated: stabilizing, residual ≤ 1e-10); scalar cases closed form at 50 digits; NOT MATLAB output"}


def M(a):
    a = np.atleast_2d(np.asarray(a, dtype=float))
    return {"dtype": "f64", "shape": list(a.shape), "data": [float(x) for x in a.flatten(order="C")]}


def MF(a):  # the classic MATLAB A(:) mistake: column-major flattening
    a = np.atleast_2d(np.asarray(a, dtype=float))
    return {"dtype": "f64", "shape": list(a.shape), "data": [float(x) for x in a.flatten(order="F")]}


def cl(v):
    v = sorted(np.asarray(v, dtype=complex).ravel(), key=lambda z: (z.real, -z.imag))
    return [[float(z.real), float(z.imag)] for z in v]


def canon(o):
    return json.dumps(o, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


class Saver:
    def __init__(self, op):
        self.op, self.count = op, 0
        self.dir = f"golden/python-control/{op}/{VER}"
        shutil.rmtree(self.dir, ignore_errors=True); os.makedirs(self.dir)

    def save(self, family, request, expected=None, expected_error=None, extra=None):
        case = {"spec": "aeoi/0.4", "operator": self.op, "operator_version": VER, "case_family": family, "request": request, "reference_env": ENV}
        if expected is not None: case["expected"] = expected
        if expected_error is not None: case["expected_error"] = expected_error
        if extra: case.update(extra)
        h = hashlib.sha256(canon(case).encode()).hexdigest()[:12]
        json.dump(case, open(f"{self.dir}/{family}_{h}.json", "w"), indent=1, ensure_ascii=False, allow_nan=False)
        self.count += 1


def are_check(A, B, Q, R, S, X, disc):
    """(K, closed-loop eigenvalues, scaled residual, stabilizing) of a candidate solution X."""
    if disc:
        K = np.linalg.solve(R + B.T @ X @ B, B.T @ X @ A + S.T)
        res = A.T @ X @ A - X - (A.T @ X @ B + S) @ K + Q
        den = np.linalg.norm(Q) + np.linalg.norm(X) * (1 + np.linalg.norm(A) ** 2) + (np.linalg.norm(A) * np.linalg.norm(X) * np.linalg.norm(B) + np.linalg.norm(S)) ** 2 / np.linalg.norm(R)
    else:
        K = np.linalg.solve(R, B.T @ X + S.T)
        res = A.T @ X + X @ A - (X @ B + S) @ K + Q
        den = np.linalg.norm(Q) + 2 * np.linalg.norm(A) * np.linalg.norm(X) + np.linalg.norm(B @ np.linalg.solve(R, B.T)) * np.linalg.norm(X) ** 2
    E = np.linalg.eigvals(A - B @ K)
    stab = bool(np.all(np.abs(E) < 1)) if disc else bool(np.all(E.real < 0))
    return K, E, float(np.linalg.norm(res) / den), stab


def weight_psd(Q, R, S):
    W = np.block([[Q, S], [S.T, R]])
    return bool(np.linalg.eigvalsh(W).min() >= -1e-10 * np.linalg.norm(W))


def are_ref(A, B, Q, R, S, disc):
    """python-control (scipy backend) and scipy directly; both must agree and be validated. None if not valid."""
    try:
        if disc:
            X, E, K = ct.dare(A, B, Q, R, S, method="scipy")
            X2 = sla.solve_discrete_are(A, B, Q, R, s=S)
        else:
            X, E, K = ct.care(A, B, Q, R, S, method="scipy")
            X2 = sla.solve_continuous_are(A, B, Q, R, s=S)
    except Exception:
        return None
    X = (X + X.T) / 2
    K, E, res, stab = are_check(A, B, Q, R, S, X, disc)
    if not stab or res > 1e-10 or np.linalg.norm(X - X2) > 1e-8 * np.linalg.norm(X):
        return None
    return X, K, E


def are_req(A, B, Q, R, S=None):
    r = {"A": M(A), "B": M(B), "Q": M(Q), "R": M(R)}
    if S is not None: r["S"] = M(S)
    return r


def are_exp(X, K, E, Q, R, S):
    return {"X": M(X), "K": M(K), "L": cl(E), "weight_psd": weight_psd(Q, R, S), "cond_X": float(np.linalg.cond(X))}


def mistake(req, A):
    r = json.loads(json.dumps(req)); r["A"] = MF(A); return r


A3 = np.array([[0., 1., 0.], [0., 0., 1.], [-6., -11., -6.]]) + np.array([[0, 0, 0], [0.5, 0, 0], [0, 0.2, 0]])  # non-symmetric
B3 = np.array([[0., 1.], [1., 0.], [2., 1.]])

for op, disc in (("control.math.care", False), ("control.math.dare", True)):
    sv = Saver(op)

    def randA(n):
        X = rng.standard_normal((n, n))
        return X / np.sqrt(n) * rng.uniform(0.5, 1.5) if disc else X

    def add(family, A, B, Q, R, S=None, extra=None):
        Sz = np.zeros(B.shape) if S is None else S
        ref = are_ref(A, B, Q, R, Sz, disc)
        if ref is None:
            return False
        sv.save(family, are_req(A, B, Q, R, S), are_exp(*ref, Q, R, Sz), extra=extra)
        return True

    k = 0
    while k < 12:
        n = int(rng.integers(1, 9)); m = int(rng.integers(1, 4)); A = randA(n); B = rng.standard_normal((n, m))
        L = rng.standard_normal((n, n)); Q = L @ L.T + 0.1 * np.eye(n); R = np.diag(rng.uniform(0.5, 2, m))
        k += add("random", A, B, Q, R)
    k = 0
    while k < 5:
        n = int(rng.integers(2, 6)); m = int(rng.integers(1, 3)); A = randA(n); B = rng.standard_normal((n, m))
        Q = 2 * np.eye(n); R = np.eye(m); S = 0.2 * rng.standard_normal((n, m))
        k += add("cross_term", A, B, Q, R, S)
    # Q indefinite, stabilizing solution exists (validated) — what distinguishes care/dare from lqr/dlqr (AR-2)
    k = 0
    while k < 6:
        n = int(rng.integers(2, 6)); m = int(rng.integers(1, 3)); X0 = rng.standard_normal((n, n))
        A = X0 / (1.2 * max(abs(np.linalg.eigvals(X0)))) if disc else X0 - (max(np.linalg.eigvals(X0).real) + 0.5) * np.eye(n)
        B = rng.standard_normal((n, m)); L = rng.standard_normal((n, n)); Q = 0.1 * L @ L.T - 0.2 * np.eye(n); R = np.eye(m)
        if weight_psd(Q, R, np.zeros((n, m))):
            continue
        k += add("indefinite_Q", A, B, Q, R)
    # memory order (V-5 / O-3): non-symmetric A, with the column-major mistake request for the runner's section-0 check
    A = sla.expm(A3 * 0.1) if disc else A3
    req = are_req(A, B3, np.diag([1., 2., 3.]), np.eye(2))
    assert add("memory_order_nonsymmetric", A, B3, np.diag([1., 2., 3.]), np.eye(2), extra={"column_major_mistake_request": mistake(req, A)})
    # scalar closed form, 50 digits: care a=1,b=1,q=1,r=1 -> x = 1 + √2 ; dare a=1,b=1,q=1,r=1 -> x = (1 + √5)/2
    if disc:
        x = (1 + mp.sqrt(5)) / 2; kk = x / (1 + x)
        assert abs(x * x - x - 1) < mp.mpf(10) ** -45                      # x = x − x²/(1+x) + 1  ⇔  x² − x − 1 = 0
    else:
        x = 1 + mp.sqrt(2); kk = x
        assert abs(2 * x - x * x + 1) < mp.mpf(10) ** -45                   # 2x − x² + 1 = 0
    xf, kf = float(x), float(kk)
    pole = 1 - kf
    ref = are_ref(np.eye(1), np.eye(1), np.eye(1), np.eye(1), np.zeros((1, 1)), disc)
    assert abs(ref[0][0, 0] - xf) <= 4e-16 * xf, (ref[0], xf)
    sv.save("scalar_closed_form", are_req(np.eye(1), np.eye(1), np.eye(1), np.eye(1)),
            {"X": M([[xf]]), "K": M([[kf]]), "L": [[pole, 0.0]], "weight_psd": True, "cond_X": 1.0, "truth": "closed form at 50 digits (mpmath)"})
    # error cases
    if disc:
        sv.save("not_stabilizable", are_req(np.diag([1.5, 0.5]), np.array([[0.], [1.]]), np.eye(2), np.eye(1)), expected_error="E.DOMAIN.NOT_STABILIZABLE")
        th = 0.3
        sv.save("unit_circle_unobservable", are_req(np.array([[np.cos(th), -np.sin(th)], [np.sin(th), np.cos(th)]]), np.array([[0.], [1.]]), np.zeros((2, 2)), np.eye(1)), expected_error="E.DOMAIN.SYMPLECTIC_UNIT_CIRCLE_EIG")
    else:
        sv.save("not_stabilizable", are_req(np.diag([1., -2.]), np.array([[0.], [1.]]), np.eye(2), np.eye(1)), expected_error="E.DOMAIN.NOT_STABILIZABLE")
        sv.save("imag_axis_unobservable", are_req(np.array([[0., 1.], [-1., 0.]]), np.array([[0.], [1.]]), np.zeros((2, 2)), np.eye(1)), expected_error="E.DOMAIN.HAMILTONIAN_IMAG_AXIS_EIG")
        # a = 0, b = r = 1, q = −1:  −x² − 1 = 0 has no real root; H = [[0, −1], [1, 0]] has eigenvalues ±j
        sv.save("indefinite_no_solution", are_req(np.zeros((1, 1)), np.eye(1), -np.eye(1), np.eye(1)), expected_error="E.DOMAIN.HAMILTONIAN_IMAG_AXIS_EIG")
    sv.save("R_indefinite", are_req(np.eye(2) * 0.5, np.eye(2), np.eye(2), np.diag([1., -1.])), expected_error="E.DOMAIN.R_NOT_POSITIVE_DEFINITE")
    sv.save("Q_not_symmetric", are_req(np.eye(2) * 0.5, np.eye(2), np.array([[1., 0.3], [0., 1.]]), np.eye(2)), expected_error="E.VALIDATION.NOT_SYMMETRIC")
    sv.save("S_wrong_shape", are_req(np.eye(2) * 0.5, np.eye(2), np.eye(2), np.eye(2), np.zeros((2, 1))), expected_error="E.VALIDATION.SHAPE")
    print(op, sv.count)

# ============================================================================================ kalman
sv = Saver("control.design.kalman")


def kal_ref(A, C, G, Qn, Rn, Nn, disc):
    """Dual problem in scipy; python-control lqe/dlqe as a second reference when Nn = 0 (it rejects Nn ≠ 0)."""
    Qd = G @ Qn @ G.T; Qd = (Qd + Qd.T) / 2; Nd = G @ Nn
    ref = are_ref(A.T, C.T, Qd, Rn, Nd, disc)
    if ref is None:
        return None
    P, K, E = ref
    L = K.T
    if not np.any(Nn):
        try:
            Lc, Pc, Ec = (ct.dlqe if disc else ct.lqe)(A, G, C, Qn, Rn)
            if np.linalg.norm(Lc - L) > 1e-8 * np.linalg.norm(L) or np.linalg.norm(Pc - P) > 1e-8 * np.linalg.norm(P):
                return None
        except Exception:
            pass
    out = {"L": M(L), "P": M(P), "poles": cl(np.linalg.eigvals(A - L @ C)), "cond_P": float(np.linalg.cond(P)), "type": "discrete" if disc else "continuous"}
    if disc:
        Sg = C @ P @ C.T + Rn
        Mi = P @ C.T @ np.linalg.inv(Sg)
        Z = P - Mi @ C @ P
        out.update({"M": M(Mi), "Z": M((Z + Z.T) / 2)})
    else:
        out.update({"M": None, "Z": None})
    return out


def kreq(A, C, Qn, Rn, G=None, Nn=None, disc=False):
    r = {"A": M(A), "C": M(C), "Qn": M(Qn), "Rn": M(Rn)}
    if G is not None: r["G"] = M(G)
    if Nn is not None: r["Nn"] = M(Nn)
    if disc: r["type"] = "discrete"
    return r


for disc in (False, True):
    tag = "discrete" if disc else "continuous"
    for fam, n_cases, with_g, with_n in (("random", 8, True, False), ("G_default", 3, False, False), ("cross_covariance", 4, True, True)):
        k = 0
        while k < n_cases:
            n = int(rng.integers(1, 7)); p = int(rng.integers(1, 3)); w = int(rng.integers(1, 4)) if with_g else n
            X0 = rng.standard_normal((n, n)); A = X0 / np.sqrt(n) * rng.uniform(0.5, 1.5) if disc else X0
            C = rng.standard_normal((p, n)); G = rng.standard_normal((n, w)) if with_g else np.eye(n)
            Lq = rng.standard_normal((w, w)); Qn = Lq @ Lq.T + 0.1 * np.eye(w); Rn = np.diag(rng.uniform(0.5, 2, p))
            Nn = 0.1 * rng.standard_normal((w, p)) if with_n else np.zeros((w, p))
            if with_n and np.linalg.eigvalsh(np.block([[Qn, Nn], [Nn.T, Rn]])).min() <= 0:
                continue
            ref = kal_ref(A, C, G, Qn, Rn, Nn, disc)
            if ref is None:
                continue
            sv.save(f"{fam}_{tag}", kreq(A, C, Qn, Rn, G if with_g else None, Nn if with_n else None, disc), ref)
            k += 1
# scalar closed forms, 50 digits.  continuous a = 0, c = 1, g = 1, qn = 1, rn = 1: p² = 1 → p = 1, l = 1, pole −1.
assert abs(mp.mpf(1) ** 2 - 1) == 0
sv.save("scalar_closed_form_continuous", kreq(np.zeros((1, 1)), np.eye(1), np.eye(1), np.eye(1)),
        {"L": M([[1.0]]), "P": M([[1.0]]), "poles": [[-1.0, 0.0]], "cond_P": 1.0, "type": "continuous", "M": None, "Z": None, "truth": "closed form"})
# discrete random walk a = 1, c = 1, qn = rn = 1: p = p − p²/(p+1) + 1 ⇔ p² − p − 1 = 0 → p = φ = (1+√5)/2;
# L = p/(p+1) = 1/φ, M = L (a = 1), Z = p·rn/(p+rn) = 1/φ, pole 1 − 1/φ
phi = (1 + mp.sqrt(5)) / 2
assert abs(phi * phi - phi - 1) < mp.mpf(10) ** -45
pf, lf = float(phi), float(phi / (phi + 1)); zf = float(phi / (phi + 1))
ref = kal_ref(np.eye(1), np.eye(1), np.eye(1), np.eye(1), np.eye(1), np.zeros((1, 1)), True)
assert abs(np.array(ref["P"]["data"])[0] - pf) < 4e-16 * pf
sv.save("scalar_closed_form_discrete", kreq(np.eye(1), np.eye(1), np.eye(1), np.eye(1), disc=True),
        {"L": M([[lf]]), "P": M([[pf]]), "poles": [[float(1 - phi / (phi + 1)), 0.0]], "cond_P": 1.0, "type": "discrete", "M": M([[lf]]), "Z": M([[zf]]), "truth": "closed form at 50 digits (mpmath)"})
# memory order: non-symmetric A
r = kreq(A3, np.array([[1., 0., 0.]]), np.eye(3), np.eye(1))
sv.save("memory_order_nonsymmetric", r, kal_ref(A3, np.array([[1., 0., 0.]]), np.eye(3), np.eye(3), np.eye(1), np.zeros((3, 1)), False), extra={"column_major_mistake_request": mistake(r, A3)})
# errors
sv.save("not_detectable_continuous", kreq(np.diag([1., -2.]), np.array([[0., 1.]]), np.eye(2), np.eye(1)), expected_error="E.DOMAIN.NOT_DETECTABLE")
sv.save("not_detectable_discrete", kreq(np.diag([1.5, 0.5]), np.array([[0., 1.]]), np.eye(2), np.eye(1), disc=True), expected_error="E.DOMAIN.NOT_DETECTABLE")
sv.save("unexcited_imag_axis", kreq(np.array([[0., 1.], [-1., 0.]]), np.array([[1., 0.]]), np.zeros((2, 2)), np.eye(1)), expected_error="E.DOMAIN.HAMILTONIAN_IMAG_AXIS_EIG")
th = 0.3
sv.save("unexcited_unit_circle", kreq(np.array([[np.cos(th), -np.sin(th)], [np.sin(th), np.cos(th)]]), np.array([[1., 0.]]), np.zeros((2, 2)), np.eye(1), disc=True), expected_error="E.DOMAIN.SYMPLECTIC_UNIT_CIRCLE_EIG")
sv.save("Rn_not_positive_definite", kreq(-np.eye(2), np.eye(2), np.eye(2), np.diag([1., 0.])), expected_error="E.DOMAIN.R_NOT_POSITIVE_DEFINITE")
sv.save("covariance_not_psd", kreq(-np.eye(1), np.eye(1), np.eye(1), np.eye(1), Nn=2 * np.eye(1)), expected_error="E.DOMAIN.COVARIANCE_NOT_PSD")
sv.save("Qn_wrong_shape", kreq(-np.eye(2), np.eye(2), np.eye(1), np.eye(2)), expected_error="E.VALIDATION.SHAPE")
sv.save("Rn_not_symmetric", kreq(-np.eye(2), np.eye(2), np.eye(2), np.array([[1., 0.5], [0., 1.]])), expected_error="E.VALIDATION.NOT_SYMMETRIC")
print("control.design.kalman", sv.count)
