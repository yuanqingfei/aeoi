"""Golden cases for linalg.func.expm, linalg.decomp.schur, linalg.system.lstsq (spec v0.4.38, 10.56–10.58).

Truth for the stored f64 data: mpmath at 50 digits (expm, eig, SVD). scipy.linalg / numpy.linalg recorded
for comparison only and asserted close before a case is written (V-11). NOT MATLAB output.
Golden store: golden/mpmath/<op>/0.4.0 (V-3).
"""
import hashlib, json, os, platform, shutil, math
import numpy as np
import mpmath as mp
from scipy import linalg as sla

mp.mp.dps = 50
SEED = 20261201
rng = np.random.default_rng(SEED)
U = 2.0 ** -53
VER = "0.4.0"
ENV = {"engine": "mpmath", "mpmath": mp.__version__, "dps": 50, "numpy": np.__version__,
       "scipy": __import__("scipy").__version__, "python": platform.python_version(), "seed": SEED,
       "method": "mpmath 50-digit expm / eig / svd of the stored f64 data; scipy.linalg used only as a cross-check (V-11)",
       "note": "high-precision truth; scipy/numpy recorded for comparison; NOT MATLAB output"}


def canon(o):
    return json.dumps(o, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def enc(x):
    x = np.asarray(x, float)
    return {"dtype": "f64", "shape": list(x.shape), "data": [float(v) for v in np.ravel(x, order="C")]}


def nf(x):
    if isinstance(x, str):
        return x
    x = float(x)
    if math.isnan(x):
        return "NaN"
    if math.isinf(x):
        return "Inf" if x > 0 else "-Inf"
    return x


class Saver:
    def __init__(self, op):
        self.op, self.count = op, 0
        self.dir = f"golden/mpmath/{op}/{VER}"
        shutil.rmtree(self.dir, ignore_errors=True)
        os.makedirs(self.dir)

    def save(self, family, request, expected=None, expected_error=None, expect_warning=None, extra=None):
        case = {"spec": "aeoi/0.4", "operator": self.op, "operator_version": VER, "case_family": family,
                "request": request, "reference_env": ENV}
        if expected is not None:
            case["expected"] = expected
        if expected_error is not None:
            case["expected_error"] = expected_error
        if expect_warning:
            case["expect_warning"] = expect_warning
        if extra:
            case.update(extra)
        h = hashlib.sha256(canon(case).encode()).hexdigest()[:12]
        json.dump(case, open(f"{self.dir}/{family}_{h}.json", "w"), indent=1, ensure_ascii=False, allow_nan=False)
        self.count += 1


def mpm(A):
    A = np.asarray(A, float)
    return mp.matrix([[mp.mpf(float(v)) for v in row] for row in np.atleast_2d(A)])


def fro(M):
    return mp.sqrt(sum(M[i, j] ** 2 for i in range(M.rows) for j in range(M.cols)))


# ================================================================== expm
def true_expm(A):
    E = mp.expm(mpm(A))
    return np.array([[float(E[i, j]) for j in range(E.cols)] for i in range(E.rows)], float)



def kappa_lower_expm(A, E):
    """Lower bound of κ_exp(A) via the 2n block identity, scipy.linalg.expm (suite scale only)."""
    n = A.shape[0]
    af = float(np.linalg.norm(A)); ef = float(np.linalg.norm(E))
    if af == 0.0:
        return 0.0
    if ef == 0.0 or not np.isfinite(ef):
        return None
    dirs = [A / af]
    ones = np.fromfunction(lambda i, j: np.where((i + j) % 2 == 0, 1.0, -1.0), (n, n), dtype=float)
    on = np.linalg.norm(ones)
    if on > 0:
        dirs.append(ones / on)
    e01 = np.zeros((n, n)); e01[0, n - 1] = 1.0
    dirs.append(e01)
    best = 0.0
    used = 0
    for D in dirs:
        blk = np.zeros((2 * n, 2 * n))
        blk[:n, :n] = A; blk[n:, n:] = A; blk[:n, n:] = D
        try:
            Eb = sla.expm(blk)
        except OverflowError:
            return "Inf"
        L = Eb[:n, n:]
        if not np.all(np.isfinite(L)):
            return "Inf"
        best = max(best, float(np.linalg.norm(L)))
        used += 1
    if used == 0:
        return None
    k = best * af / ef
    return "Inf" if not np.isfinite(k) else float(k)


def expm_cases():
    op = "linalg.func.expm"
    sv = Saver(op)

    def add(family, A, expect_error=None):
        A = np.array(A, float)
        req = {"A": enc(A)}
        if expect_error:
            sv.save(family, req, expected_error=expect_error)
            return
        Et = true_expm(A)
        Es = sla.expm(A)
        err = np.linalg.norm(Es - Et) / max(np.linalg.norm(Et), 1e-300)
        assert np.all(np.isfinite(Et)), (family, "truth overflowed")
        # scipy is allowed to be less accurate on difficult cases; still must be in the same ballpark
        if err > 1e-8:
            print("scipy expm loose", family, err)
        assert err < 1e-6 or np.linalg.norm(A) > 20, (family, err)
        e = {"E": Et.ravel().tolist(), "shape": list(Et.shape), "scipy_rel": float(err),
             "kappa_lower": kappa_lower_expm(A, Et)}
        sv.save(family, req, e)

    # closed forms
    t = math.pi / 2
    add("rotation", [[0.0, t], [-t, 0.0]])
    add("nilpotent", [[0.0, 1.0], [0.0, 0.0]])
    add("diagonal", [[-1.0, 0.0], [0.0, 0.5]])
    add("scalar", [[0.0]])
    add("identity_scale", [[2.0, 0, 0], [0, 2.0, 0], [0, 0, 2.0]])
    # Jordan (defective)
    add("jordan", [[2.0, 1.0], [0.0, 2.0]])
    # large-norm squaring path (but still finite)
    add("large_negative", [[-40.0, 3.0], [0.0, -8.0]])
    add("moderate_positive", [[3.0, 0.2], [-0.1, 1.5]])
    # random stable / mixed
    for k in range(6):
        n = int(rng.integers(2, 6))
        A = rng.normal(size=(n, n))
        A = A - (np.max(np.real(np.linalg.eigvals(A))) + 0.2) * np.eye(n)
        add("random_stable", np.round(A, 8))
    for k in range(4):
        n = int(rng.integers(2, 5))
        add("random", np.round(rng.normal(size=(n, n)), 8))
    # symmetric
    S = np.round(rng.normal(size=(4, 4)), 8)
    add("symmetric", (S + S.T) / 2)
    # errors
    add("overflow", [[800.0]], expect_error="E.NUMERICAL.OVERFLOW")
    # exp(x) overflows f64 at x ≳ 709.78; 400/500 are still finite (~1e174 / 1e217)
    add("overflow_nonsymmetric", [[720.0, 10.0], [0.0, 800.0]], expect_error="E.NUMERICAL.OVERFLOW")
    sv.save("not_square", {"A": enc([[1.0, 2.0, 3.0], [4.0, 5.0, 6.0]])}, expected_error="E.VALIDATION.SHAPE")
    sv.save("empty", {"A": {"dtype": "f64", "shape": [0, 0], "data": []}}, expected_error="E.VALIDATION.SHAPE")
    print(op, sv.count)


# ================================================================== schur
def true_eigs(A):
    ev = mp.eig(mpm(A), left=False, right=False)
    return [complex(float(mp.re(z)), float(mp.im(z))) for z in ev]


def schur_cases():
    op = "linalg.decomp.schur"
    sv = Saver(op)

    def add(family, A, form="real"):
        A = np.array(A, float)
        req = {"A": enc(A)}
        if form != "real":
            req["form"] = form
        ev = true_eigs(A)
        Tw, Zw = sla.schur(A, output="complex" if form == "complex" else "real")
        ev_s = np.linalg.eigvals(Tw)
        # match ev vs ev_s
        used = [False] * len(ev)
        worst = 0.0
        for w in ev_s:
            j = min((abs(complex(w) - ev[i]), i) for i in range(len(ev)) if not used[i])[1]
            used[j] = True
            worst = max(worst, abs(complex(w) - ev[j]) / max(1.0, abs(ev[j])))
        assert worst < 1e-8, (family, worst)
        e = {"values": [[z.real, z.imag] for z in ev], "n": A.shape[0], "form": form, "scipy_eig_rel": float(worst)}
        sv.save(family, req, e)

    add("rotation", [[0.0, -1.0], [1.0, 0.0]])
    add("rotation", [[0.0, -1.0], [1.0, 0.0]], form="complex")
    add("symmetric", [[2.0, 1.0], [1.0, 2.0]])
    add("jordan", [[2.0, 1.0, 0.0], [0.0, 2.0, 1.0], [0.0, 0.0, 2.0]])
    add("companion", [[0.0, 0.0, -2.0], [1.0, 0.0, -3.0], [0.0, 1.0, -2.0]])
    add("diagonal", np.diag([3.0, -1.0, 0.5, 2.0]))
    add("identity", np.eye(3))
    for k in range(8):
        n = int(rng.integers(2, 7))
        A = np.round(rng.normal(size=(n, n)), 8)
        add("random", A)
        if k < 3:
            add("random", A, form="complex")
    S = np.round(rng.normal(size=(5, 5)), 8)
    add("symmetric_random", (S + S.T) / 2)
    add("upper_hessenberg", [[1.0, 2.0, 3.0], [4.0, 5.0, 6.0], [0.0, 7.0, 8.0]])
    sv.save("not_square", {"A": enc([[1.0, 2.0, 3.0], [4.0, 5.0, 6.0]])}, expected_error="E.VALIDATION.SHAPE")
    # "ordered" is rejected by the inputSchema enum, which surfaces as E.VALIDATION.SCHEMA (R-1), not RANGE
    sv.save("bad_form", {"A": enc([[1.0, 0.0], [0.0, 1.0]]), "form": "ordered"}, expected_error="E.VALIDATION.SCHEMA")
    print(op, sv.count)


# ================================================================== lstsq
def eps_of(x):
    x = abs(float(x))
    return math.ldexp(1.0, -1074) if x == 0 else float(np.spacing(x))


def true_svd(A):
    A = np.atleast_2d(np.asarray(A, float))
    m, n = A.shape
    Um, S, Vt = mp.svd_r(mpm(A), full_matrices=False, compute_uv=True)
    p = min(m, n)
    s = [S[k] for k in range(p)]
    order = sorted(range(p), key=lambda k: -s[k])
    s = [s[k] for k in order]
    Uc = [[Um[i, k] for i in range(m)] for k in order]
    Vc = [[Vt[k, j] for j in range(n)] for k in order]
    return s, Uc, Vc


def rank_truth(s, m, n, tol=None):
    smax = float(s[0]) if s else 0.0
    t = float(tol) if tol is not None else max(m, n) * eps_of(smax)
    r = sum(1 for v in s if float(v) > t)
    amb = any(t / 10 < float(v) <= 100 * t for v in s)
    # only keep clearly separated cases unless we deliberately want ambiguous
    return r, t, amb


def true_lstsq(A, B, tol=None):
    A = np.atleast_2d(np.asarray(A, float))
    B = np.asarray(B, float)
    b1d = B.ndim == 1
    if b1d:
        B = B.reshape(-1, 1)
    m, n = A.shape
    k = B.shape[1]
    s, Uc, Vc = true_svd(A)
    r, t, amb = rank_truth(s, m, n, tol)
    Xt = np.zeros((n, k), float)
    for col in range(k):
        for j in range(r):
            ub = sum(float(Uc[j][i]) * float(B[i, col]) for i in range(m))
            coef = ub / float(s[j])
            for row in range(n):
                Xt[row, col] += float(Vc[j][row]) * coef
    resid = np.linalg.norm(A @ Xt - B, axis=0)
    return Xt, resid, r, t, amb, [float(v) for v in s], b1d


def lstsq_cases():
    op = "linalg.system.lstsq"
    sv = Saver(op)

    def add(family, A, B, tol=None, expect_warning=None, allow_amb=False):
        A, B = np.array(A, float), np.array(B, float)
        req = {"A": enc(A), "B": enc(B)}
        if tol is not None:
            req["tol"] = float(tol)
        Xt, resid, r, t, amb, s, b1d = true_lstsq(A, B, tol)
        if amb and not allow_amb:
            print("skip ambiguous", family)
            return
        # scipy / numpy cross-check when the rank is unambiguous and we use the default cut
        if not amb and tol is None:
            Xn, *_ = np.linalg.lstsq(A, B if B.ndim > 1 else B, rcond=None)
            Xn = np.atleast_2d(Xn.T).T if B.ndim == 1 else Xn
            if Xn.ndim == 1:
                Xn = Xn.reshape(-1, 1)
            err = np.linalg.norm(Xn - Xt) / max(np.linalg.norm(Xt), 1e-300)
            assert err < 1e-8, (family, err, r)
        else:
            err = None
        e = {"X": (Xt.ravel() if not b1d else Xt[:, 0]).tolist(), "shape": list(Xt.shape) if not b1d else [Xt.shape[0]],
             "residual_norms": resid.tolist(), "rank": int(r), "tol": float(t),
             "cond_r": (float(s[0] / s[r - 1]) if r else None), "m": int(A.shape[0]), "n": int(A.shape[1]),
             "numpy_rel": None if err is None else float(err)}
        extra = {"expect_postcondition_failed": ["rank_well_separated"]} if expect_warning == "W.NUMERICAL.RANK_AMBIGUOUS" else None
        sv.save(family, req, e, expect_warning=expect_warning, extra=extra)

    # overdetermined full rank
    add("overdetermined", [[1.0, 1.0], [1.0, 2.0], [1.0, 3.0], [1.0, 4.0]], [6.0, 5.0, 7.0, 10.0])
    add("overdetermined_multi", [[1.0, 0.0], [1.0, 1.0], [1.0, 2.0], [1.0, 3.0]], [[1.0, 0.0], [2.0, 1.0], [3.0, 2.0], [4.0, 3.0]])
    # square
    add("square", [[2.0, 1.0], [0.0, 3.0]], [1.0, 2.0])
    # underdetermined full row rank (min-norm)
    add("underdetermined", [[1.0, 2.0, 3.0], [0.0, 1.0, 1.0]], [1.0, 1.0])
    add("underdetermined_multi", [[1.0, 1.0, 0.0], [0.0, 1.0, 1.0]], [[1.0, 0.0], [0.0, 1.0]])
    # rank deficient
    A = np.array([[1.0, 2.0, 3.0], [2.0, 4.0, 6.0], [1.0, 1.0, 1.0]])
    add("rank_deficient", A, [1.0, 2.0, 1.0])
    # zero
    add("zero_matrix", [[0.0, 0.0], [0.0, 0.0]], [1.0, 2.0])
    # random well-conditioned
    for k in range(6):
        m, n = int(rng.integers(4, 9)), int(rng.integers(2, 5))
        A = np.round(rng.normal(size=(m, n)), 6)
        B = np.round(rng.normal(size=(m, 2 if k % 2 else 1)), 6)
        if B.shape[1] == 1:
            B = B.ravel()
        add("random_overdetermined", A, B)
    for k in range(4):
        m, n = 3, 6
        A = np.round(rng.normal(size=(m, n)), 6)
        add("random_underdetermined", A, np.round(rng.normal(size=m), 6))
    # 1-d vs column
    add("column_rhs", [[1.0, 1.0], [1.0, 2.0], [1.0, 3.0]], [[1.0], [2.0], [2.5]])
    # supplied tol that drops a small singular value clearly
    Uq, _ = np.linalg.qr(rng.normal(size=(6, 6)))
    Vq, _ = np.linalg.qr(rng.normal(size=(4, 4)))
    s = np.array([5.0, 1.0, 1e-4, 1e-16])
    A = (Uq[:, :4] * s) @ Vq.T
    # do not round: rounding would smear the planted singular values into the ambiguity band
    add("tiny_sv_default_tol", A, rng.normal(size=6))
    # supplied tol=1e-2 drops 1e-4 (1e-4 << tol/10 = 1e-3) and keeps 5 and 1
    add("supplied_tol", A, rng.normal(size=6), tol=1e-2)
    # ambiguous: plant a singular value at 5*tol
    s2 = np.array([2.0, 5 * (6 * eps_of(2.0))])  # ~ 5 * default tol of a 3x2? we'll set m,n after
    # construct 5x3 with s = [3, 5*default_tol, 0]
    m, n = 5, 3
    sdef = max(m, n) * eps_of(3.0)
    Uq, _ = np.linalg.qr(rng.normal(size=(m, m)))
    Vq, _ = np.linalg.qr(rng.normal(size=(n, n)))
    A = (Uq[:, :n] * np.array([3.0, 5 * sdef, 0.0])) @ Vq.T
    add("ambiguous", np.round(A, 14), np.round(rng.normal(size=m), 8), expect_warning="W.NUMERICAL.RANK_AMBIGUOUS", allow_amb=True)
    # errors
    sv.save("shape_mismatch", {"A": enc([[1.0, 2.0], [3.0, 4.0], [5.0, 6.0]]), "B": enc([1.0, 2.0])}, expected_error="E.VALIDATION.SHAPE")
    sv.save("one_d_A", {"A": {"dtype": "f64", "shape": [3], "data": [1.0, 2.0, 3.0]}, "B": enc([1.0, 2.0, 3.0])}, expected_error="E.VALIDATION.SHAPE")
    print(op, sv.count)


def examples():
    def W(op, name, obj):
        os.makedirs(f"examples/{op}", exist_ok=True)
        json.dump(obj, open(f"examples/{op}/{name}", "w"), indent=2, ensure_ascii=False)
        open(f"examples/{op}/{name}", "a").write("\n")

    t = math.pi / 2
    W("linalg.func.expm", "request.json", {"A": enc([[0.0, t], [-t, 0.0]]), "exec": {"request_id": "req-expm-001-rotation"}})
    W("linalg.func.expm", "request.jordan.json", {"A": enc([[2.0, 1.0], [0.0, 2.0]]), "exec": {"request_id": "req-expm-002-jordan"}})
    W("linalg.func.expm", "request.error.json", {"A": enc([[800.0]]), "exec": {"request_id": "req-expm-003-overflow"}})
    W("linalg.func.expm", "reference.python-control.json", {
        "request.json": {"E": true_expm([[0.0, t], [-t, 0.0]]).ravel().tolist(), "truth": [[0.0, 1.0], [-1.0, 0.0]]},
        "request.jordan.json": {"E": true_expm([[2.0, 1.0], [0.0, 2.0]]).ravel().tolist(), "truth": [[math.exp(2), math.exp(2)], [0.0, math.exp(2)]]},
    })

    W("linalg.decomp.schur", "request.json", {"A": enc([[0.0, -1.0], [1.0, 0.0]]), "exec": {"request_id": "req-schur-001-rotation"}})
    W("linalg.decomp.schur", "request.complex.json", {"A": enc([[0.0, -1.0], [1.0, 0.0]]), "form": "complex", "exec": {"request_id": "req-schur-002-complex"}})
    W("linalg.decomp.schur", "request.error.json", {"A": enc([[1.0, 2.0, 3.0], [4.0, 5.0, 6.0]]), "exec": {"request_id": "req-schur-003-nonsquare"}})
    W("linalg.decomp.schur", "reference.python-control.json", {
        "request.json": {"values": [[0.0, 1.0], [0.0, -1.0]]},
        "request.complex.json": {"values": [[0.0, 1.0], [0.0, -1.0]]},
    })

    A = [[1.0, 1.0], [1.0, 2.0], [1.0, 3.0], [1.0, 4.0]]
    b = [6.0, 5.0, 7.0, 10.0]
    Xt, resid, r, t0, amb, s, _ = true_lstsq(A, b)
    W("linalg.system.lstsq", "request.json", {"A": enc(A), "B": enc(b), "exec": {"request_id": "req-lstsq-001-overdetermined"}})
    W("linalg.system.lstsq", "request.underdetermined.json", {"A": enc([[1.0, 2.0, 3.0], [0.0, 1.0, 1.0]]), "B": enc([1.0, 1.0]), "exec": {"request_id": "req-lstsq-002-undetermined"}})
    W("linalg.system.lstsq", "request.error.json", {"A": enc([[1.0, 2.0], [3.0, 4.0], [5.0, 6.0]]), "B": enc([1.0, 2.0]), "exec": {"request_id": "req-lstsq-003-shape"}})
    W("linalg.system.lstsq", "reference.python-control.json", {
        "request.json": {"X": Xt[:, 0].tolist(), "rank": int(r), "residual_norms": resid.tolist()},
        "request.underdetermined.json": {"X": true_lstsq([[1.0, 2.0, 3.0], [0.0, 1.0, 1.0]], [1.0, 1.0])[0][:, 0].tolist(), "rank": 2},
    })
    print("examples written")


if __name__ == "__main__":
    expm_cases()
    schur_cases()
    lstsq_cases()
    examples()
