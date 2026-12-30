"""Golden cases for the opt-in exact fallback of linalg.system.solve (profile 10.19 LS-10).

Reference: Gaussian elimination on the exact normal equations over fractions.Fraction, each component rounded once
to the nearest binary64; cross-checked here against a 120-digit mpmath SVD of the same stored data. NOT MATLAB output.
Only fallback_*.json in the store of gen_golden_linsolve.py is replaced.
"""
import glob, hashlib, json, os, platform, random
from fractions import Fraction as F
import mpmath as mp

mp.mp.dps = 120
OP, VER = "linalg.system.solve", "0.4.0"
DIR = f"golden/python-control/{OP}/{VER}"
ENV = {"engine": "python fractions (exact normal equations), cross-checked by mpmath SVD at 120 digits", "mpmath": mp.__version__,
       "python": platform.python_version(), "note": "NOT MATLAB output"}
for f in glob.glob(f"{DIR}/fallback_*.json"):
    os.remove(f)


def save(family, request, **more):
    case = {"spec": "aeoi/0.4", "operator": OP, "operator_version": VER, "case_family": "fallback_" + family, "request": request, "reference_env": ENV, **more}
    h = hashlib.sha256(json.dumps(case, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()[:12]
    with open(f"{DIR}/fallback_{family}_{h}.json", "w", encoding="utf-8") as out:
        json.dump(case, out, indent=1, ensure_ascii=False)


def enc(rows, vector=False):
    return {"dtype": "f64", "shape": [len(rows)] if vector else [len(rows), len(rows[0])], "data": [float(v) for r in rows for v in r]}


def solve(a, b):
    m, n, k = len(a), len(a[0]), len(b[0])
    A = [[F(v) for v in r] for r in a]; B = [[F(v) for v in r] for r in b]
    s = [[sum(A[i][p] * A[i][q] for i in range(m)) for q in range(n)] + [sum(A[i][p] * B[i][j] for i in range(m)) for j in range(k)] for p in range(n)]
    for c in range(n):
        p = next(r for r in range(c, n) if s[r][c])
        s[c], s[p] = s[p], s[c]
        s[c] = [v / s[c][c] for v in s[c]]
        for r in range(n):
            if r != c:
                s[r] = [u - s[r][c] * v for u, v in zip(s[r], s[c])]
    x = [float(s[i][n + j]) for i in range(n) for j in range(k)]
    u, sv, vt = mp.svd_r(mp.matrix(a))
    check = vt.T * mp.diag([1 / v for v in sv]) * u.T * mp.matrix(b)
    # Compare before rounding: dyadic data can put a component exactly on a rounding tie.
    size = max(abs(v) for r in s for v in r[n:])
    for i in range(n):
        for j in range(k):
            ref = mp.mpf(s[i][n + j].numerator) / s[i][n + j].denominator
            assert abs(check[i, j] - ref) <= mp.mpf(10) ** -60 * max(mp.mpf(size.numerator) / size.denominator, mp.mpf(1) / 10**30), "references disagree"
    return x, float(max(sv) / min(sv))


def case(family, a, b, method="exact_normal_equations", vector=True, **options):
    x, kappa = solve(a, b)
    n, k = len(a[0]), len(b[0])
    save(family, {"A": enc(a), "b": enc(b, vector), **options},
         expected={"x": x, "x_true": x, "shape": [n] if vector else [n, k], "kappa": kappa, "kappa_norm": "2", "method": method},
         **({"expect_warning": "W.NUMERICAL.ILL_CONDITIONED"} if method == "exact_normal_equations" else {}))


# The two protective stops of the 300-case panel (blind-solve-20 and blind-solve-40), with their original targets.
with open("eval/reliability/blind-300.jsonl", encoding="utf-8") as src:
    rows = {r["id"]: r["params"]["arguments"] for r in map(json.loads, src)}
for cid in ("blind-solve-20", "blind-solve-40"):
    q = rows[cid]
    (m, n), kb = q["A"]["shape"], q["b"]["shape"]
    k = kb[1] if len(kb) == 2 else 1
    a = [q["A"]["data"][i * n:(i + 1) * n] for i in range(m)]
    b = [q["b"]["data"][i * k:(i + 1) * k] for i in range(m)]
    case(cid.replace("-", "_"), a, b, vector=len(kb) == 1, fallback="exact", target_relative_error=q["target_relative_error"])
    save(cid.replace("-", "_") + "_off", q, expected_error="E.NUMERICAL.RANK_UNRELIABLE")

eps = 2.0 ** -52
near = [[1.0, 1.0], [1.0, 1.0 + eps], [1.0, 1.0]]
case("near_dependent", near, [[1.0], [2.0], [4.0]], fallback="exact")
case("multi_rhs", near, [[1.0, 0.1], [2.0, 0.2], [4.0, 0.7]], vector=False, fallback="exact", target_relative_error=1e-15)
case("zero_rhs", near, [[0.0], [0.0], [0.0]], fallback="exact", target_relative_error=0.0)
rng = random.Random(20261230)
a = [[rng.gauss(0, 1) for _ in range(4)] for _ in range(9)]
for r in a: r[3] *= 2.0 ** -70
case("scaled_column", a, [[rng.gauss(0, 1)] for _ in range(9)], fallback="exact")
# Accepted by QR: the option must not change the method.
case("not_needed", [[1.0, 0.0], [1.0, 1.0], [1.0, 2.0], [1.0, 3.0]], [[1.0], [3.0], [5.0], [7.5]], method="householder_qr", fallback="exact")
# No solution: exact deficiency, square systems (outside the fallback), solution beyond binary64.
save("rank_deficient", {"A": enc([[1.0, 2.0], [2.0, 4.0], [3.0, 6.0]]), "b": enc([[1.0], [2.0], [4.0]], True), "fallback": "exact"}, expected_error="E.NUMERICAL.SINGULAR")
save("square_singular", {"A": enc([[1.0, 2.0], [2.0, 4.0]]), "b": enc([[1.0], [2.0]], True), "fallback": "exact"}, expected_error="E.NUMERICAL.SINGULAR")
save("not_representable", {"A": enc([[1.0, 0.0], [0.0, 1e-300], [0.0, 0.0]]), "b": enc([[1.0], [1e20], [0.0]], True), "fallback": "exact"}, expected_error="E.NUMERICAL.OVERFLOW")
save("bad_value", {"A": enc(near), "b": enc([[1.0], [2.0], [4.0]], True), "fallback": "always"}, expected_error="E.VALIDATION.SCHEMA")
print("linsolve fallback golden:", len(glob.glob(f"{DIR}/fallback_*.json")))
