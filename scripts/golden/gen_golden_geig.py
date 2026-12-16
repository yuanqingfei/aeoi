"""Golden cases for linalg.decomp.geig (spec v0.4.57, 10.85).

Reference values are computed for the *stored* f64 pair with mpmath (60 digits): either the
eigenvalues of B^-1 A (B invertible), or shift-invert on (B - sigma A)^-1 A for a regular pencil with
singular B.  Infinite eigenvalues are identified by 1 + sigma*mu = 0 at the shift-invert level and
written as "Inf"; indeterminate (alpha = beta = 0) eigenvalues are "NaN".  For singular pencils the
finite part is computed from the regular subpencil after removing the known common null vector; scipy's
full-pencil result is not reliable there and is not used as truth.  scipy.linalg.eigvals (LAPACK) is
recorded as an independent cross-check when the pencil is regular.

NOT MATLAB output.  Sorting follows AEOI 10.85: finite (Re, |Im|) ascending with conjugate pairs
adjacent and positive Im first, then Inf, then NaN.
"""
import hashlib
import json
import math
import os
import platform
import shutil

import numpy as np
import scipy
from scipy import linalg as sla
import mpmath as mp

mp.mp.dps = 60
SEED = 20261215
rng = np.random.default_rng(SEED)
OP, VER = "linalg.decomp.geig", "0.4.0"
ENV = {
    "engine": "mpmath 60 digits (B^-1 A / shift-invert) with scipy.linalg.eigvals cross-check",
    "numpy": np.__version__,
    "scipy": scipy.__version__,
    "mpmath": mp.__version__,
    "python": platform.python_version(),
    "seed": SEED,
    "note": "NOT MATLAB output",
}
DIR = f"golden/mpmath/{OP}/{VER}"
shutil.rmtree(DIR, ignore_errors=True)
os.makedirs(DIR)
INF = complex(math.inf, 0.0)
NAN = complex(math.nan, 0.0)


def canon(o):
    return json.dumps(o, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


count = 0


def save(family, request, expected=None, expected_error=None, **extra):
    global count
    case = {
        "spec": "aeoi/0.4",
        "operator": OP,
        "operator_version": VER,
        "case_family": family,
        "request": request,
        "reference_env": ENV,
    }
    if expected is not None:
        case["expected"] = expected
    if expected_error is not None:
        case["expected_error"] = expected_error
    case.update(extra)
    h = hashlib.sha256(canon(case).encode()).hexdigest()[:12]
    with open(f"{DIR}/{family}_{h}.json", "w") as f:
        json.dump(case, f, indent=1, ensure_ascii=False, allow_nan=False)
    count += 1


def numfield(x):
    if isinstance(x, str):
        return x
    if math.isnan(x):
        return "NaN"
    if math.isinf(x):
        return "Inf" if x > 0 else "-Inf"
    return float(x)


def enc(M):
    A = np.asarray(M, float)
    return {"dtype": "f64", "shape": list(A.shape), "data": [numfield(float(x)) for x in A.ravel()]}


def sort_values(vals):
    finite, infs, nans = [], [], []
    for z in vals:
        re, im = float(z.real), float(z.imag)
        if math.isnan(re) or math.isnan(im):
            nans.append(complex(re, im))
        elif math.isinf(re) or math.isinf(im):
            infs.append(complex(re, im))
        else:
            finite.append(complex(re, im))
    finite.sort(key=lambda z: (z.real, abs(z.imag), z.imag < 0))
    infs.sort(key=lambda z: (z.real, abs(z.imag), z.imag < 0))
    # NaN entries are indistinguishable for ordering purposes; keep the deterministic input order.
    return finite + infs + nans


def enc_values(vals):
    return [[numfield(z.real), numfield(z.imag)] for z in vals]


def mpmat(A):
    return mp.matrix([[mp.mpf(float(x)) for x in row] for row in A])


def shift_truth(A, B):
    Am, Bm = mpmat(A), mpmat(B)
    n = A.shape[0]
    for sig in [0, 1, -1, 2, -2, 3, -3, 4, -4, 5, -5, 8, -8, 0.5, -0.5, 10, -10, 0.25, -0.25]:
        s = mp.mpf(sig)
        M = Bm - s * Am
        try:
            inv = mp.inverse(M)
        except Exception:
            continue
        C = inv * Am
        E, _ = mp.eig(C, left=False, right=True)
        vals = []
        for mu in E:
            den = 1 + s * mu
            if abs(den) < mp.mpf("1e-30"):
                vals.append(INF)
            else:
                lam = mu / den
                vals.append(complex(float(mp.re(lam)), float(mp.im(lam))))
        return vals
    return None


def truth(A, B, mode="auto"):
    A, B = np.asarray(A, float), np.asarray(B, float)
    if mode == "manual":
        raise ValueError("manual truth needs an explicit list")
    if mode == "all_nan":
        return [NAN] * A.shape[0]
    if mode == "subpencil":
        v = shift_truth(A[1:, 1:], B[1:, 1:])
        if v is None:
            raise RuntimeError("subpencil is singular")
        return v + [NAN]
    v = shift_truth(A, B)
    if v is None:
        raise RuntimeError("pencil is singular; pass mode=subpencil/all_nan/manual")
    return v


def key(z):
    if math.isnan(z.real) or math.isnan(z.imag):
        return (2, 0.0, 0.0, False)
    if math.isinf(z.real) or math.isinf(z.imag):
        return (1, z.real, abs(z.imag), z.imag < 0)
    return (0, z.real, abs(z.imag), z.imag < 0)


def compare_sets(got, want, rel_tol=1e-8, abs_tol=1e-12):
    """Nearest matching of finite values; Inf/NaN counts must agree."""
    gf = [z for z in got if math.isfinite(z.real) and math.isfinite(z.imag)]
    wf = [z for z in want if math.isfinite(z.real) and math.isfinite(z.imag)]
    gi = sum(1 for z in got if not math.isnan(z.real) and not math.isnan(z.imag) and math.isinf(z.real))
    wi = sum(1 for z in want if not math.isnan(z.real) and not math.isnan(z.imag) and math.isinf(z.real))
    gn = sum(1 for z in got if math.isnan(z.real) or math.isnan(z.imag))
    wn = sum(1 for z in want if math.isnan(z.real) or math.isnan(z.imag))
    if len(gf) != len(wf) or gi != wi or gn != wn:
        return False
    used = set()
    for w in wf:
        j = min((j for j in range(len(gf)) if j not in used), key=lambda j: abs(gf[j] - w), default=None)
        if j is None:
            return False
        used.add(j)
        if abs(gf[j] - w) > rel_tol * max(abs(w), abs_tol):
            return False
    return True


def case(family, A, B, mode="auto", manual=None, vectors=True, rel_tol=1e-9, abs_tol=1e-300,
         residual_small=None, scipy_check=True, extra_expected=None, **flags):
    A, B = np.asarray(A, float), np.asarray(B, float)
    tv = list(manual) if manual is not None else truth(A, B, mode)
    tv = sort_values(tv)
    req = {"A": enc(A), "B": enc(B)}
    if vectors is False:
        req["vectors"] = False
    if scipy_check:
        try:
            sc = sla.eigvals(A, B)
            sc = [complex(float(z.real), float(z.imag)) for z in sc]
            if not compare_sets(sc, tv, rel_tol=2e-6, abs_tol=1e-8):
                print(f"  note: scipy disagrees with the high-precision truth on {family} (not used as truth)")
        except Exception as exc:
            print(f"  note: scipy could not solve {family}: {exc}")
    if residual_small is None:
        residual_small = not any(math.isnan(z.real) or math.isnan(z.imag) for z in tv)
    exp = {
        "values_true": enc_values(tv),
        "value_rel_tol": rel_tol,
        "value_abs_tol": abs_tol,
        "residual_small": residual_small,
    }
    if extra_expected:
        exp.update(extra_expected)
    if not residual_small:
        flags.setdefault("expect_postcondition_failed", ["residual_small"])
    save(family, req, exp, **flags)


# ------------------------------------------------------------------ regular pencils
case("scalar_ratio", [[2.0]], [[3.0]])
case("real_pair", [[1.0, 2.0], [3.0, 4.0]], [[0.5, 0.0], [0.0, 1.0]])
case("complex_pair", [[0.0, -1.0], [1.0, 0.0]], [[1.0, 0.0], [0.0, 1.0]])
case("complex_pair_shifted", [[1.0, -2.0], [2.0, 1.0]], np.eye(2))
for n in (3, 5):
    A = rng.normal(size=(n, n))
    B = rng.normal(size=(n, n))
    case(f"random_invertible_{n}", A, B)
case("repeated_diagonal", np.diag([1.0, 1.0, 2.0]), np.diag([1.0, 1.0, 1.0]), manual=[complex(1, 0), complex(1, 0), complex(2, 0)])
case("repeated_distinct_scales", np.diag([1.0, 1.0, 2.0]), np.diag([1.0, 2.0, 1.0]), manual=[complex(1, 0), complex(0.5, 0), complex(2, 0)])
case("defective_jordan", [[2.0, 1.0, 0.0], [0.0, 2.0, 1.0], [0.0, 0.0, 2.0]], np.eye(3),
     manual=[complex(2, 0), complex(2, 0), complex(2, 0)], rel_tol=1e-8)
case("zero_eigenvalue", [[0.0, 0.0], [0.0, 1.0]], np.eye(2), abs_tol=1e-12)
case("zero_matrix_A", np.zeros((2, 2)), np.eye(2), abs_tol=1e-12)
case("near_singular_B", np.eye(2), np.diag([1.0, 1e-8]))
case("symmetric_pair", [[2.0, -1.0, 0.0], [-1.0, 2.0, -1.0], [0.0, -1.0, 2.0]], np.eye(3))

# extreme overall and relative scales
A0 = np.array([[2.0, 0.0], [1.0, 3.0]])
B0 = np.eye(2)
case("both_tiny", A0 * 1e-200, B0 * 1e-200)
case("both_huge", A0 * 1e200, B0 * 1e200)
case("mismatch_A_small_B_large", A0 * 1e-100, B0 * 1e100)
case("mismatch_A_large_B_small", A0 * 1e100, B0 * 1e-100)
# review of v0.4.57: general (non-triangular) pencils with an extreme ‖A‖/‖B‖ ratio. EISPACK qzit's
# shift quantities are quadratic in a/b: 1e80/1e-80 overflowed (E.NUMERICAL.OVERFLOW) and 1e-200/1
# returned NaN eigenvectors before A and B were scaled separately.
A1 = np.array([[1.0, 2.0, 0.0, 1.0], [-3.0, 1.0, 1.0, 0.0], [0.0, 1.0, 2.0, -1.0], [1.0, 0.0, 1.0, 3.0]])
B1 = np.array([[2.0, 1.0, 0.0, 0.0], [0.0, 1.0, 1.0, 0.0], [1.0, 0.0, 3.0, 1.0], [0.0, 1.0, 0.0, 2.0]])
case("general_ratio_huge", A1 * 1e80, B1 * 1e-80)
case("general_A_tiny", A1 * 1e-200, B1)

# ------------------------------------------------------------------ singular B, infinite eigenvalues
case("singular_B_diagonal", [[1.0, 0.0], [0.0, 2.0]], [[1.0, 0.0], [0.0, 0.0]],
     manual=[complex(1, 0), INF])
case("zero_B_rotation", [[0.0, -1.0], [1.0, 0.0]], np.zeros((2, 2)), manual=[INF, INF])
case("singular_B_upper_triangular", [[1.0, 2.0, 3.0], [0.0, 4.0, 5.0], [0.0, 0.0, 6.0]],
     [[1.0, 1.0, 1.0], [0.0, 2.0, 2.0], [0.0, 0.0, 0.0]], manual=[complex(1, 0), complex(2, 0), INF])
case("infinite_plus_complex", [[1.0, 0.0, 0.0], [0.0, 0.0, -1.0], [0.0, 1.0, 0.0]],
     np.diag([0.0, 1.0, 1.0]), manual=[complex(0, 1), complex(0, -1), INF])
_A = rng.normal(size=(3, 3))
_B = rng.normal(size=(3, 3))
_B[-1, :] = 0.0
case("singular_B_random", _A, _B)

# ------------------------------------------------------------------ singular pencils (indeterminate)
case("singular_pencil_diagonal", [[0.0, 0.0], [0.0, 1.0]], [[0.0, 0.0], [0.0, 1.0]],
     manual=[complex(1, 0), NAN], scipy_check=False)
_A = rng.normal(size=(3, 3))
_B = rng.normal(size=(3, 3))
_A[:, 0] = 0.0
_B[:, 0] = 0.0
case("singular_pencil_random", _A, _B, mode="subpencil", scipy_check=False)
case("all_zero_pair", np.zeros((2, 2)), np.zeros((2, 2)), mode="all_nan", scipy_check=False)

# vectors = false
_A = rng.normal(size=(3, 3))
_B = rng.normal(size=(3, 3))
case("values_only", _A, _B, vectors=False)

# ------------------------------------------------------------------ errors
save("not_square_A", {"A": enc(rng.normal(size=(2, 3))), "B": enc(np.eye(2))}, expected_error="E.VALIDATION.SHAPE")
save("not_square_B", {"A": enc(np.eye(2)), "B": enc(rng.normal(size=(2, 3)))}, expected_error="E.VALIDATION.SHAPE")
save("mismatch", {"A": enc(np.eye(2)), "B": enc(np.eye(3))}, expected_error="E.VALIDATION.SHAPE")
save("vector_A", {"A": enc([1.0, 2.0]), "B": enc(np.eye(2))}, expected_error="E.VALIDATION.SHAPE")
save("complex_A", {"A": {"dtype": "c128", "shape": [1, 1], "data": [[1.0, 1.0]]}, "B": enc([[1.0]])}, expected_error="E.VALIDATION.DTYPE")
save("complex_B", {"A": enc([[1.0]]), "B": {"dtype": "c128", "shape": [1, 1], "data": [[1.0, 1.0]]}}, expected_error="E.VALIDATION.DTYPE")
save("nan_A", {"A": {"dtype": "f64", "shape": [1, 1], "data": ["NaN"]}, "B": enc([[1.0]])}, expected_error="E.VALIDATION.NON_FINITE")
save("inf_B", {"A": enc([[1.0]]), "B": {"dtype": "f64", "shape": [1, 1], "data": ["Inf"]}}, expected_error="E.VALIDATION.NON_FINITE")
save("missing_B", {"A": enc([[1.0]])}, expected_error="E.VALIDATION.SCHEMA")
save("bad_vectors", {"A": enc([[1.0]]), "B": enc([[1.0]]), "vectors": "yes"}, expected_error="E.VALIDATION.SCHEMA")

# ------------------------------------------------------------------ examples (requests + reference truth)
E = f"examples/{OP}"
os.makedirs(E, exist_ok=True)
A_ex = np.array([[2.0, -1.0, 0.0], [-1.0, 2.0, -1.0], [0.0, -1.0, 2.0]])
B_ex = 3.0 * np.eye(3)
A_sing = np.array([[1.0, 0.0], [0.0, 2.0]])
B_sing = np.array([[1.0, 0.0], [0.0, 0.0]])
A_bad = np.array([[1.0, 2.0, 3.0], [4.0, 5.0, 6.0]])
B_bad = np.eye(2)
ex = {
    "request.json": {"A": enc(A_ex), "B": enc(B_ex)},
    "request.singular_b.json": {"A": enc(A_sing), "B": enc(B_sing)},
    "request.error.json": {"A": enc(A_bad), "B": enc(B_bad)},
}
ref = {"note": "mpmath 60 digits for the stored f64 pair, AEOI ordering; NOT MATLAB output"}
for name, req in ex.items():
    with open(f"{E}/{name}", "w") as f:
        json.dump(req, f, indent=2, ensure_ascii=False)
        f.write("\n")
    if name == "request.error.json":
        continue
    if name == "request.json":
        tv = sort_values(truth(A_ex, B_ex))
    else:
        tv = sort_values([complex(1.0, 0.0), INF])
    ref[name] = {"values_true": enc_values(tv)}
with open(f"{E}/reference.python-control.json", "w") as f:
    json.dump(ref, f, indent=1, ensure_ascii=False)
    f.write("\n")

print("geig golden:", count)
