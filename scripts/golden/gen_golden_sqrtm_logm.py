"""Golden cases for linalg.func.sqrtm (10.83) and linalg.func.logm (10.84), spec v0.4.55.

Truth for the stored f64 data: mpmath at 50 digits. The Schur form is mpmath's own (mp.schur); the
triangular square-root recurrence and the inverse-scaling square roots use the branch convention fixed
by the profile (negative real eigenvalues: sqrt = +i*sqrt|a|, log = ln|a| + i*pi). For logm the final
triangular log is mpmath.logm of the scaled matrix near I, multiplied by 2^s. scipy.linalg.sqrtm/logm
are recorded as a V-11 cross-check only. NOT MATLAB output.
Golden store: golden/mpmath/<op>/0.4.0 (V-3).
"""
import hashlib, json, math, os, platform, shutil, warnings
import numpy as np
import mpmath as mp
from scipy import linalg as sla

mp.mp.dps = 50
SEED = 20261215
rng = np.random.default_rng(SEED)
U = 2.0 ** -53
VER = "0.4.0"
ENV = {"engine": "mpmath", "mpmath": mp.__version__, "dps": 50, "numpy": np.__version__,
       "scipy": __import__("scipy").__version__, "python": platform.python_version(), "seed": SEED,
       "method": "mpmath 50-digit Schur + triangular sqrt / inverse scaling and squaring of the stored f64 data; "
                 "scipy.linalg.sqrtm / logm as a V-11 cross-check; NOT MATLAB output"}


def canon(o):
    return json.dumps(o, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def enc(x):
    x = np.asarray(x, float)
    return {"dtype": "f64", "shape": list(x.shape), "data": [float(v) for v in np.ravel(x, order="C")]}


def enc_c(x):
    x = np.asarray(x, complex)
    return {"dtype": "c128", "shape": list(x.shape),
            "data": [[float(z.real), float(z.imag)] for z in np.ravel(x, order="C")]}


class Saver:
    def __init__(self, op):
        self.op, self.count = op, 0
        self.dir = f"golden/mpmath/{op}/{VER}"
        shutil.rmtree(self.dir, ignore_errors=True)
        os.makedirs(self.dir)

    def save(self, family, request, expected=None, expected_error=None, expect_warning=None):
        case = {"spec": "aeoi/0.4", "operator": self.op, "operator_version": VER, "case_family": family,
                "request": request, "reference_env": ENV}
        if expected is not None:
            case["expected"] = expected
        if expected_error is not None:
            case["expected_error"] = expected_error
        if expect_warning:
            case["expect_warning"] = expect_warning
        h = hashlib.sha256(canon(case).encode()).hexdigest()[:12]
        json.dump(case, open(f"{self.dir}/{family}_{h}.json", "w"), indent=1, ensure_ascii=False, allow_nan=False)
        self.count += 1


def mpm(A):
    A = np.asarray(A, float)
    return mp.matrix([[mp.mpf(float(v)) for v in row] for row in A])


def norm1_mp(M):
    n = M.rows
    return max(mp.fsum(abs(M[i, j]) for i in range(n)) for j in range(n))


def norm_inf_mp(M):
    n = M.rows
    return max(mp.fsum(abs(M[i, j]) for j in range(n)) for i in range(n))


def csqrt_mp(z):
    z = mp.mpc(z)
    re, im = mp.re(z), mp.im(z)
    if im == 0:
        if re >= 0:
            return mp.mpc(mp.sqrt(re), 0)
        return mp.mpc(0, mp.sqrt(-re))
    r = mp.sqrt(re * re + im * im)
    if re >= 0:
        x = mp.sqrt((r + re) / 2)
        y = im / (2 * x)
    else:
        y = mp.sqrt((r - re) / 2)
        if im < 0:
            y = -y
        x = im / (2 * y)
    return mp.mpc(x, y)


def sqrt_triu_mp(T):
    n = T.rows
    R = mp.matrix(n, n)
    for j in range(n):
        d = T[j, j]
        R[j, j] = mp.mpc(0) if d == 0 else csqrt_mp(d)
        for i in range(j - 1, -1, -1):
            s = mp.fsum(R[i, k] * R[k, j] for k in range(i + 1, j))
            num = T[i, j] - s
            if num == 0:
                R[i, j] = mp.mpc(0)
                continue
            den = R[i, i] + R[j, j]
            if den == 0:
                raise ZeroDivisionError("trial root does not exist")
            R[i, j] = num / den
    return R


def truth_sqrt(A):
    M = mpm(A)
    Q, T = mp.schur(M)
    R = sqrt_triu_mp(T)
    X = Q * R * Q.H
    return X


def truth_log(A):
    M = mpm(A)
    Q, T = mp.schur(M)
    n = T.rows
    I = mp.eye(n)
    B, s = T, 0
    while norm_inf_mp(B - I) > mp.mpf("0.125"):
        B = sqrt_triu_mp(B)
        s += 1
        if s > 200:
            raise RuntimeError("truth log did not scale")
    L = Q * (mp.logm(B) * (2 ** s)) * Q.H
    return L


def to_np(M):
    return np.array([[complex(M[i, j]) for j in range(M.cols)] for i in range(M.rows)], dtype=complex)


def imag_significant(X):
    n = X.shape[0]
    scale = max(1.0, float(np.linalg.norm(X, 1)))
    return bool(np.max(np.abs(X.imag)) > 1e-10 * scale)


def eig_singular(A):
    lam = np.linalg.eigvals(np.asarray(A, float))
    tol = A.shape[0] * np.finfo(float).eps * (np.max(np.abs(lam)) if lam.size else 0.0)
    return int(sum(1 for z in lam if abs(z) <= tol))


def store_matrix(X, is_complex):
    flat = np.ravel(X, order="C")
    if is_complex:
        return [[float(z.real), float(z.imag)] for z in flat]
    return [float(z.real) for z in flat]


def sqrtm_cases():
    op = "linalg.func.sqrtm"
    sv = Saver(op)

    def add(family, A, singular_warn=False, scipy_check=True):
        A = np.asarray(A, float)
        req = {"A": enc(A)}
        Xp = truth_sqrt(A)
        assert np.all(np.isfinite(to_np(Xp)))
        X = to_np(Xp)
        is_c = imag_significant(X)
        zeros = eig_singular(A)
        singular = zeros > 0
        if not singular and scipy_check:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                Xs = sla.sqrtm(A)
            err = np.linalg.norm(Xs - X) / max(np.linalg.norm(X), 1.0)
            assert err < 1e-8, (family, "scipy sqrtm cross-check", err)
        else:
            err = None
        e = {"X": store_matrix(X, is_c), "X_shape": list(A.shape), "shape": list(A.shape),
             "complex_result": is_c, "singular": singular, "method": "schur_bjorck_hammarling",
             "scipy_rel": err}
        sv.save(family, req, expected=e,
                expect_warning="W.DOMAIN.MATRIX_SINGULAR" if singular_warn else None)

    add("diagonal", [[4.0, 0.0], [0.0, 9.0]])
    add("symmetric_spd", [[2.0, 1.0], [1.0, 2.0]])
    add("rotation", [[0.0, -1.0], [1.0, 0.0]])
    add("complex_pair_positive_re", [[1.0, -2.0], [2.0, 1.0]])
    add("complex_pair_negative_re", [[-1.0, -2.0], [2.0, -1.0]])
    add("negative_diagonal", [[-4.0, 0.0], [0.0, 9.0]])
    add("negative_jordan", [[-1.0, 1.0], [0.0, -1.0]])
    add("mixed_negative_and_rotation",
        [[-1.0, 0.0, 0.0, 0.0], [0.0, 4.0, 0.0, 0.0], [0.0, 0.0, 0.0, -1.0], [0.0, 0.0, 1.0, 0.0]])
    add("jordan_positive", [[4.0, 1.0], [0.0, 4.0]])
    add("singular_diagonal", [[0.0, 0.0], [0.0, 4.0]], singular_warn=True)
    add("singular_semisimple", [[2.0, -2.0], [-2.0, 2.0]], singular_warn=True)
    add("identity", np.eye(3))
    add("scalar_positive", [[16.0]])
    add("scalar_negative", [[-9.0]])
    add("large_scale", [[1.0e6, 0.0], [0.0, 4.0e6]])
    # v0.4.56 regressions. tiny_scale: ‖A‖ ≈ 1e-200 made the Schur kernel's Householder norms underflow
    # (sums of squares); the kernel now scales by a power of two. near_negative_axis_pair: eigenvalues
    # −1 ± 1e-17i; the kernel's EISPACK-only deflation test used to split the block into two real −1's
    # (complex i·I); with the LAPACK Ahues–Tisseur test the principal root is the real rotation (as MATLAB).
    add("tiny_scale", 1e-200 * np.array([[2.0, 1.0], [1.0, 3.0]]))
    add("tiny_scale", 1e-200 * np.array([[2.0, 0.0], [1.0, 3.0]]))
    add("huge_scale", 1e200 * np.array([[2.0, 1.0], [1.0, 3.0]]))
    # scipy 1.12 sqrtm splits this block too and returns i·I, so the cross-check is skipped (the truth
    # is mp.schur + principal triangular roots at 50 digits; it gives the real rotation [[0, −1], [1, 0]]).
    add("near_negative_axis_pair", [[-1.0, -1e-17], [1e-17, -1.0]], scipy_check=False)
    for k in range(3):
        n = int(rng.integers(3, 5))
        B = rng.normal(size=(n, n))
        lam = np.linalg.eigvals(B)
        B = B + (np.max(lam.real) + 0.5) * np.eye(n)
        add("random_positive_spectrum", np.round(B, 8))
    # errors
    sv.save("not_square", {"A": enc([[1.0, 2.0, 3.0], [4.0, 5.0, 6.0]])}, expected_error="E.VALIDATION.SHAPE")
    sv.save("vector", {"A": enc([1.0, 2.0])}, expected_error="E.VALIDATION.SHAPE")
    sv.save("empty", {"A": {"dtype": "f64", "shape": [0, 0], "data": []}}, expected_error="E.VALIDATION.SHAPE")
    sv.save("nonfinite", {"A": {"dtype": "f64", "shape": [2, 2], "data": [1.0, "NaN", 0.0, 4.0]}},
            expected_error="E.VALIDATION.NON_FINITE")
    sv.save("complex_input", {"A": enc_c([[1.0 + 1j, 0.0], [0.0, 4.0]])}, expected_error="E.VALIDATION.DTYPE")
    sv.save("no_square_root", {"A": enc([[0.0, 1.0], [0.0, 0.0]])}, expected_error="E.DOMAIN.NO_SQUARE_ROOT")
    print(op, sv.count)
    return sv


def logm_cases():
    op = "linalg.func.logm"
    sv = Saver(op)

    def add(family, A, nonprincipal_warn=False, scipy_check=True, exitflag=0, warn=None):
        A = np.asarray(A, float)
        req = {"A": enc(A)}
        Lp = truth_log(A)
        assert np.all(np.isfinite(to_np(Lp)))
        L = to_np(Lp)
        is_c = imag_significant(L)
        if scipy_check:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                Ls = sla.logm(A)
            err = np.linalg.norm(Ls - L) / max(np.linalg.norm(L), 1.0)
            assert err < 1e-8, (family, "scipy logm cross-check", err)
        else:
            err = None
        e = {"L": store_matrix(L, is_c), "L_shape": list(A.shape), "shape": list(A.shape),
             "complex_result": is_c, "principal": not nonprincipal_warn,
             "exitflag": exitflag, "method": "schur_inverse_scaling_squaring", "scipy_rel": err}
        sv.save(family, req, expected=e,
                expect_warning=warn or ("W.DOMAIN.NON_PRINCIPAL_BRANCH" if nonprincipal_warn else None))

    add("diagonal", [[4.0, 0.0], [0.0, 9.0]])
    add("triangular", [[4.0, 1.0], [0.0, 9.0]])
    add("rotation_90", [[0.0, -1.0], [1.0, 0.0]])
    th = 4.0
    add("rotation_above_pi", [[math.cos(th), -math.sin(th)], [math.sin(th), math.cos(th)]])
    add("symmetric_spd", [[2.0, 1.0], [1.0, 2.0]])
    add("complex_pair_negative_re", [[-1.0, 2.0], [-2.0, -1.0]])
    add("negative_diagonal", [[-4.0, 0.0], [0.0, 9.0]], nonprincipal_warn=True)
    add("negative_jordan", [[-1.0, 1.0], [0.0, -1.0]], nonprincipal_warn=True)
    add("mixed_negative_and_rotation",
        [[-1.0, 0.0, 0.0, 0.0], [0.0, 4.0, 0.0, 0.0], [0.0, 0.0, 0.0, -1.0], [0.0, 0.0, 1.0, 0.0]],
        nonprincipal_warn=True)
    add("identity", np.eye(3))
    add("scalar_positive", [[16.0]])
    add("large_scale", [[1.0e6, 1.0], [0.0, 4.0e6]])
    # v0.4.56 regressions (see sqrtm_cases). For near_negative_axis_pair scipy.linalg.logm and mpmath.logm
    # both return the non-principal ±iπ·I; the principal logarithm is the real (π − 1e-17)·[[0, −1], [1, 0]],
    # which the truth (mp.schur + principal triangular square roots) gives, so the scipy cross-check is skipped.
    add("tiny_scale", 1e-200 * np.array([[2.0, 1.0], [1.0, 3.0]]))
    add("huge_scale", 1e200 * np.array([[2.0, 1.0], [1.0, 3.0]]))
    add("near_negative_axis_pair", [[-1.0, -1e-17], [1e-17, -1.0]], scipy_check=False)
    # ‖T − I‖ is dominated by the off-diagonal 1e30, halved by each square root: 100 square roots do not
    # reach θ₇, so exitflag = 1 (MATLAB's flag), yet the result log = [[0, 1e30], [0, 0]] is exact (LG-7).
    add("nonnormal_max_square_roots", [[1.0, 1e30], [0.0, 1.0]], exitflag=1, warn="W.NUMERICAL.MAX_SQUARE_ROOTS")
    add("near_identity", np.eye(3) + 1e-6 * np.array([[2.0, 1.0, 0.0], [1.0, 3.0, -1.0], [0.0, -1.0, 1.0]]))
    # v0.4.68: near I with a complex-conjugate pair (A = e^{B·1e-4}, the A_d of a fast-sampled oscillator):
    # the principal logarithm is real; the old ‖Im L‖ > 10·n·u·‖L‖ test returned c128 since ‖L‖ ≪ ‖A‖.
    add("near_identity_rotation", sla.expm(1e-4 * np.array([[-2.3, 1.9, 0.0], [-1.9, -2.3, 0.0], [0.0, 1.0, -0.5]])))
    for k in range(4):
        n = int(rng.integers(2, 5))
        B = rng.normal(size=(n, n))
        B = B * (0.3 / max(1.0, np.linalg.norm(B, 2)))
        A = sla.expm(B).real
        add("log_of_expm", np.round(A, 8))
    # errors
    sv.save("not_square", {"A": enc([[1.0, 2.0, 3.0], [4.0, 5.0, 6.0]])}, expected_error="E.VALIDATION.SHAPE")
    sv.save("empty", {"A": {"dtype": "f64", "shape": [0, 0], "data": []}}, expected_error="E.VALIDATION.SHAPE")
    sv.save("nonfinite", {"A": {"dtype": "f64", "shape": [2, 2], "data": [1.0, 2.0, 0.0, "Inf"]}},
            expected_error="E.VALIDATION.NON_FINITE")
    sv.save("complex_input", {"A": enc_c([[1.0 + 1j, 0.0], [0.0, 4.0]])}, expected_error="E.VALIDATION.DTYPE")
    sv.save("singular_diagonal", {"A": enc([[0.0, 0.0], [0.0, 4.0]])}, expected_error="E.DOMAIN.NO_LOGARITHM")
    sv.save("singular_nonsymmetric", {"A": enc([[0.0, 1.0], [0.0, 2.0]])}, expected_error="E.DOMAIN.NO_LOGARITHM")
    sv.save("singular_nilpotent", {"A": enc([[0.0, 1.0], [0.0, 0.0]])}, expected_error="E.DOMAIN.NO_LOGARITHM")
    print(op, sv.count)
    return sv


def write_examples():
    def W(op, name, obj):
        os.makedirs(f"examples/{op}", exist_ok=True)
        json.dump(obj, open(f"examples/{op}/{name}", "w"), indent=2, ensure_ascii=False, allow_nan=False)
        open(f"examples/{op}/{name}", "a").write("\n")

    # sqrtm: 2x2 second-difference operator [[5,-4],[-4,5]] -> [[2,-1],[-1,2]]
    A = [[5.0, -4.0], [-4.0, 5.0]]
    W("linalg.func.sqrtm", "request.json", {"A": enc(A), "exec": {"request_id": "req-sqrtm-001-difference"}})
    X = to_np(truth_sqrt(A))
    W("linalg.func.sqrtm", "request.negative.json", {"A": enc([[-4.0, 0.0], [0.0, 9.0]]),
                                                     "exec": {"request_id": "req-sqrtm-002-negative"}})
    W("linalg.func.sqrtm", "request.singular.json", {"A": enc([[0.0, 0.0], [0.0, 4.0]]),
                                                     "exec": {"request_id": "req-sqrtm-003-singular"}})
    W("linalg.func.sqrtm", "request.error.json", {"A": enc([[0.0, 1.0], [0.0, 0.0]]),
                                                  "exec": {"request_id": "req-sqrtm-004-no-root"}})
    W("linalg.func.sqrtm", "reference.python-control.json", {
        "request.json": {"X": X.real.ravel().tolist(), "truth": [[float(x.real) for x in row] for row in X]},
        "request.negative.json": {"X": [[0.0, 2.0], [0.0, 0.0], [0.0, 0.0], [3.0, 0.0]],
                                  "truth": [[[0.0, 2.0], [0.0, 0.0]], [[0.0, 0.0], [3.0, 0.0]]]},
    })
    # logm
    B = [[2.0, 1.0], [1.0, 2.0]]
    W("linalg.func.logm", "request.json", {"A": enc(B), "exec": {"request_id": "req-logm-001-symmetric"}})
    W("linalg.func.logm", "request.negative.json", {"A": enc([[-4.0, 0.0], [0.0, 9.0]]),
                                                    "exec": {"request_id": "req-logm-002-negative"}})
    W("linalg.func.logm", "request.error.json", {"A": enc([[0.0, 0.0], [0.0, 4.0]]),
                                                 "exec": {"request_id": "req-logm-004-singular-error"}})
    L = to_np(truth_log(B))
    W("linalg.func.logm", "reference.python-control.json", {
        "request.json": {"L": L.real.ravel().tolist(), "truth": [[float(x.real) for x in row] for row in L]},
        "request.negative.json": {"L": [[math.log(4.0), math.pi], [0.0, 0.0], [0.0, 0.0], [math.log(9.0), 0.0]],
                                  "truth": [[[math.log(4.0), math.pi], [0.0, 0.0]], [[0.0, 0.0], [math.log(9.0), 0.0]]]},
    })


if __name__ == "__main__":
    sqrtm_cases()
    logm_cases()
    write_examples()
    print("examples written")
