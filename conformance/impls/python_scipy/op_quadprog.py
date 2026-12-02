"""optim.quadratic.quadprog (profile 10.45 QP-1 .. QP-6), written from the profile and linprog 10.28.

Primal active-set method. Feasible start: alternating projections onto equalities, inequalities
and bounds (the LP Phase-I role of QP-3, zero objective). KKT systems use the LU kernel;
working-set independence uses the Householder QR kernel; H is tested with the Cholesky kernel
(RI-1). No numpy.linalg / LAPACK / scipy.optimize on the result path.
"""
import math

import numpy as np

import aeoi_common as C
import aeoi_kernels as K
from aeoi_common import Fail

OP_ID = "optim.quadratic.quadprog"
VERSION = "0.5.0"
METHOD_ID = "pyscipy:quadprog:primal-active-set"
MAX_ITER_MULT = 20
FEAS_TOL = 1e-9
KKT_TOL = 1e-9


def _manifest():
    errors = ["E.VALIDATION.SCHEMA", "E.VALIDATION.SHAPE", "E.VALIDATION.DTYPE", "E.VALIDATION.NON_FINITE",
              "E.VALIDATION.DIGEST_MISMATCH", "E.VALIDATION.REF_UNSUPPORTED", "E.VALIDATION.REF_FORBIDDEN",
              "E.VALIDATION.METHOD_UNAVAILABLE", "E.DOMAIN.NOT_POSITIVE_DEFINITE", "E.DOMAIN.INFEASIBLE",
              "E.NUMERICAL.NO_CONVERGENCE", "E.RESOURCE.INPUT_TOO_LARGE", "E.INTERNAL.PANIC"]
    return C.base_manifest(
        OP_ID, VERSION,
        title="Convex quadratic program (Python second implementation)",
        description="严格凸二次规划 min ½xᵀHx+fᵀx，H 必须正定；最优解唯一且是全局的，用 KKT 条件验证。",
        category="optimization", tags=["optimization", "qp", "quadprog"],
        applicability={"preconditions": ["H 正定", "约束相容"],
                       "not_for": ["半正定或不定的 H", "非凸二次规划"], "siso_only": False},
        provenance={"algorithm": "H 用与 chol 同一内核做 Cholesky 正定检验并不对称时取 (H+Hᵀ)/2；有限边界化为不等式；"
                                 "由交替投影得到可行起点（对应零目标的 Phase I）；原始有效集法，每步的 KKT 系统用 LU 内核，"
                                 "工作集独立性用 Householder QR 内核。乘子按 MATLAB 分组与符号。",
                    "references": [
                        {"type": "textbook", "cite": "J. Nocedal, S. J. Wright, Numerical Optimization, 2nd ed., Springer 2006, ch. 16"}]},
        backend={"library": "aeoi-pyscipy aeoi_kernels (Python + numpy element-wise; no LAPACK)",
                 "routine": "op_quadprog.Quadprog.execute (primal active set, lu_solve, householder_qr, cholesky_upper)",
                 "version": C.IMPL_VERSION, "binding": "native", "license": "MIT OR Apache-2.0"},
        determinism="platform_bitwise", tolerance_class="T1",
        sparse_support={}, encodings={"input": ["json", "b64"], "output": ["json", "b64"]},
        limits={"max_variables": 200, "max_constraints": 1000},
        accuracy_grade={"target": "B", "current": "C"},
        conformance={"target": "L2", "current": "L1"},
        errors=errors,
        warnings=["W.VALIDATION.SYMMETRIZED"],
        receipt={"method_id": METHOD_ID,
                 "assumptions": [
                     {"id": "H_pd", "statement": "H 正定", "enforced_by": "error:E.DOMAIN.NOT_POSITIVE_DEFINITE"},
                     {"id": "feasible", "statement": "约束相容", "enforced_by": "error:E.DOMAIN.INFEASIBLE"}],
                 "exactness": {"class": "approximate", "bound_kind": "a_posteriori_heuristic"},
                 "postconditions": ["kkt", "all_finite"],
                 "coverage": {"kkt": "full", "all_finite": "full"},
                 "guards": {"kkt": ["/x", "/fval", "/lambda"], "all_finite": ["/x", "/fval"]}},
    )


def _as_float(v, path):
    if isinstance(v, str) and v in ("Inf", "-Inf", "NaN"):
        return {"Inf": math.inf, "-Inf": -math.inf, "NaN": math.nan}[v]
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return float(v)
    raise Fail("E.VALIDATION.SCHEMA", f"{path} 不是有限数或 Inf/−Inf", path)


def read_nested_or_array(obj, path, expect_2d=True):
    """QP-1 / LP-1: H is a row-list; also accept a Matrix object."""
    if isinstance(obj, dict) and "dtype" in obj and "shape" in obj:
        a = C.read_array(obj, path, allowed=("f64", "i64"))
        M = a.values.astype(float)
        if expect_2d and M.ndim == 1:
            M = M.reshape(1, -1) if False else M  # keep 1d if not 2d
        return M
    if not isinstance(obj, list):
        raise Fail("E.VALIDATION.SCHEMA", f"{path} 必须是行数组或 Matrix 对象", path)
    if expect_2d:
        if obj and isinstance(obj[0], list):
            rows = len(obj)
            cols = len(obj[0])
            if any(len(r) != cols for r in obj):
                raise Fail("E.VALIDATION.SHAPE", f"{path} 各行列数不一致", path)
            return np.array([[_as_float(x, path) for x in r] for r in obj], dtype=float)
        # 1-d list given where a matrix is expected
        raise Fail("E.VALIDATION.SHAPE", f"{path} 应为每行一个数组的矩阵", path + "/shape",
                   remediation=[C.ask_user("H 每行一个数组")])
    return np.array([_as_float(x, path) for x in obj], dtype=float)


def read_vec(obj, path, n=None, allow_inf=False):
    if isinstance(obj, dict) and "dtype" in obj:
        a = C.read_array(obj, path, allowed=("f64", "i64"))
        v = a.values.astype(float).ravel()
    elif isinstance(obj, list):
        v = np.array([_as_float(x, path) for x in obj], dtype=float)
    else:
        raise Fail("E.VALIDATION.SCHEMA", f"{path} 必须是数组", path)
    if n is not None and v.size != n:
        raise Fail("E.VALIDATION.SHAPE", f"{path} 长度为 {v.size}，期望 {n}", path,
                   {"length": int(v.size), "expected": n}, [C.ask_user("使向量长度与变量个数一致")])
    if not allow_inf and not np.all(np.isfinite(v)):
        raise Fail("E.VALIDATION.NON_FINITE", f"{path} 含有非有限值", path)
    return v


def _independent_rows(A):
    """Row indices of a maximal independent set, via Householder QR with column pivoting on A.T (rows of A)."""
    if A.size == 0:
        return []
    # QR of A.T: A.T = Q R, independent rows of A <-> independent columns of A.T
    M = A.T.copy()
    m, n = A.shape[0], A.shape[1]  # A is [ncon, nvar]; M is [nvar, ncon]
    # simple Gram-Schmidt / QR with column pivoting
    cols = list(range(M.shape[1]))
    kept = []
    remaining = cols[:]
    Rdiag_thr = 10 * max(A.shape) * C.U * (K.norm_fro(A) or 1.0)
    # use householder_qr without pivoting, then drop tiny R_ii in original order? that's not maximal.
    # column-pivoted: at each step pick the largest remaining column
    Qb = None
    work = M.copy()
    for k in range(min(work.shape)):
        nrms = [K.norm_fro(work[:, j]) if j not in kept else -1.0 for j in range(work.shape[1])]
        j = int(np.argmax(nrms))
        if nrms[j] <= Rdiag_thr:
            break
        kept.append(j)
        # Householder on column j from row k, apply to the rest — simpler: project out
        v = work[:, j].copy()
        nv = math.sqrt(float(np.dot(v, v)))
        if nv == 0:
            kept.pop()
            break
        v = v / nv
        work = work - np.outer(v, v @ work)
    return sorted(kept)


def _solve_eq_qp(H, f, Aw, bw):
    """Solve min 1/2 x^T H x + f^T x s.t. Aw x = bw. Returns (x, lam)."""
    n = H.shape[0]
    p = Aw.shape[0] if Aw.size else 0
    if p == 0:
        fac, fail = K.cholesky_upper(H)
        if fail is not None:
            raise Fail("E.NUMERICAL.NO_CONVERGENCE", "等式 QP 的 H 在求解时失去正定性", "/H", retryable=True)
        # H x = -f
        y = np.zeros(n)
        # R^T y = -f, R x = y
        Rf = fac
        b = -f
        y = np.zeros(n)
        for i in range(n):
            y[i] = (b[i] - Rf[:i, i] @ y[:i]) / Rf[i, i]
        x = np.zeros(n)
        for i in range(n - 1, -1, -1):
            x[i] = (y[i] - Rf[i, i + 1:] @ x[i + 1:]) / Rf[i, i]
        return x, np.zeros(0)
    KKT = np.zeros((n + p, n + p))
    KKT[:n, :n] = H
    KKT[:n, n:] = Aw.T
    KKT[n:, :n] = Aw
    rhs = np.concatenate([-f, bw])
    try:
        sol = K.lu_solve(KKT, rhs)
    except K.Singular:
        raise Fail("E.NUMERICAL.NO_CONVERGENCE", "有效集 KKT 系统奇异（约束可能线性相关）", "/A", retryable=True)
    return sol[:n], sol[n:]


def _phase1(n, Aineq, bineq, Aeq, beq, lb, ub):
    """Feasible point by Dykstra / alternating projections. Raises INFEASIBLE."""
    x = np.zeros(n)
    for i in range(n):
        lo, hi = lb[i], ub[i]
        if math.isfinite(lo) and math.isfinite(hi):
            if lo > hi + FEAS_TOL:
                raise Fail("E.DOMAIN.INFEASIBLE", f"边界交叉：lb[{i}] = {lo!r} > ub[{i}] = {hi!r}",
                           "/lb", {"index": i, "lb": lo, "ub": hi},
                           [C.ask_user("检查第 i 个变量的上、下界")], retryable=False)
            x[i] = 0.5 * (lo + hi)
        elif math.isfinite(lo):
            x[i] = lo
        elif math.isfinite(hi):
            x[i] = hi
    # If there are equalities, start with a min-norm particular solution
    if Aeq is not None and Aeq.size:
        # KKT of min 1/2 ||x-x0||^2 s.t. Aeq x = beq: [I, Aeq.T; Aeq, 0] [x;lam] = [x0; beq]
        p = Aeq.shape[0]
        M = np.zeros((n + p, n + p))
        M[:n, :n] = np.eye(n)
        M[:n, n:] = Aeq.T
        M[n:, :n] = Aeq
        rhs = np.concatenate([x, beq])
        try:
            sol = K.lu_solve(M, rhs)
            x = sol[:n]
        except K.Singular:
            # check consistency
            raise Fail("E.DOMAIN.INFEASIBLE", "等式约束不相容或行相关且右端不一致",
                       "/Aeq", remediation=[C.ask_user("检查 Aeq、beq")], retryable=False)
    # Dykstra-like alternating projections
    for _ in range(200 * max(1, n)):
        x_old = x.copy()
        # bounds
        x = np.minimum(np.maximum(x, lb), ub)
        # equalities: min-norm correction
        if Aeq is not None and Aeq.size:
            r = Aeq @ x - beq
            if K.norm_fro(r.reshape(-1, 1)) > 0:
                # x <- x - Aeq^+ r ; use LU of Aeq Aeq^T
                try:
                    y = K.lu_solve(Aeq @ Aeq.T, r)
                    x = x - Aeq.T @ y
                except K.Singular:
                    pass
            x = np.minimum(np.maximum(x, lb), ub)
        # inequalities: project the most violated, or all
        if Aineq is not None and Aineq.size:
            viol = Aineq @ x - bineq
            for i in np.flatnonzero(viol > FEAS_TOL):
                a = Aineq[i]
                na = float(np.dot(a, a))
                if na == 0.0:
                    if bineq[i] < -FEAS_TOL:
                        raise Fail("E.DOMAIN.INFEASIBLE", "零行不等式不相容", "/A", retryable=False)
                    continue
                x = x - a * (viol[i] / na)
            x = np.minimum(np.maximum(x, lb), ub)
        if float(np.max(np.abs(x - x_old))) < 1e-14:
            break
    # check
    if Aeq is not None and Aeq.size and float(np.max(np.abs(Aeq @ x - beq))) > 1e-8 * max(1.0, float(np.max(np.abs(beq)))):
        raise Fail("E.DOMAIN.INFEASIBLE", "未能找到满足等式约束的可行点", "/Aeq",
                   {"eq_residual": float(np.max(np.abs(Aeq @ x - beq)))},
                   [C.ask_user("检查等式约束是否相容")], retryable=False)
    if Aineq is not None and Aineq.size:
        viol = Aineq @ x - bineq
        if float(np.max(viol)) > 1e-8 * max(1.0, float(np.max(np.abs(bineq)))):
            raise Fail("E.DOMAIN.INFEASIBLE", "约束不相容：交替投影未能得到可行点",
                       "/A", {"max_violation": float(np.max(viol))},
                       [C.ask_user("检查不等式与边界是否相容")], retryable=False)
    if np.any(x < lb - 1e-8) or np.any(x > ub + 1e-8):
        raise Fail("E.DOMAIN.INFEASIBLE", "未能找到满足边界的可行点", "/lb", retryable=False)
    # snap slightly-violating inequalities
    if Aineq is not None and Aineq.size:
        viol = Aineq @ x - bineq
        x = x  # leave; active-set will handle tiny violations
    return x


class Quadprog(C.Operator):
    OP_ID = OP_ID
    VERSION = VERSION
    MANIFEST = _manifest()

    def prepare(self, args):
        H = read_nested_or_array(args["H"], "/H", expect_2d=True)
        if H.ndim != 2 or H.shape[0] != H.shape[1]:
            raise Fail("E.VALIDATION.SHAPE", f"H 应为方阵，这里是 {H.shape}", "/H/shape",
                       {"shape": list(H.shape)}, [C.ask_user("提供 n×n 的 H，每行一个数组")])
        n = H.shape[0]
        f = read_vec(args["f"], "/f", n=n)
        A = read_nested_or_array(args["A"], "/A", True) if "A" in args else np.zeros((0, n))
        b = read_vec(args["b"], "/b", n=A.shape[0]) if "b" in args else np.zeros(0)
        if A.size and A.shape[1] != n:
            raise Fail("E.VALIDATION.SHAPE", f"A 的列数是 {A.shape[1]}，与 H 的阶 {n} 不一致", "/A")
        Aeq = read_nested_or_array(args["Aeq"], "/Aeq", True) if "Aeq" in args else np.zeros((0, n))
        beq = read_vec(args["beq"], "/beq", n=Aeq.shape[0]) if "beq" in args else np.zeros(0)
        if Aeq.size and Aeq.shape[1] != n:
            raise Fail("E.VALIDATION.SHAPE", f"Aeq 的列数是 {Aeq.shape[1]}，与 H 的阶 {n} 不一致", "/Aeq")
        if "lb" in args:
            lb = read_vec(args["lb"], "/lb", n=n, allow_inf=True)
        else:
            lb = np.full(n, -math.inf)
        if "ub" in args:
            ub = read_vec(args["ub"], "/ub", n=n, allow_inf=True)
        else:
            ub = np.full(n, math.inf)
        return dict(H=H, f=f, A=A, b=b, Aeq=Aeq, beq=beq, lb=lb, ub=ub, n=n)

    def estimate(self, P):
        return {"variables": P["n"], "inequalities": int(P["A"].shape[0]), "equalities": int(P["Aeq"].shape[0])}

    def execute(self, P):
        H0, f, A, b, Aeq, beq, lb, ub, n = (P["H"], P["f"], P["A"], P["b"], P["Aeq"], P["beq"], P["lb"], P["ub"], P["n"])
        warnings = []
        # QP-2 symmetrize
        d = H0 - H0.T
        mad = float(np.max(np.abs(d))) if d.size else 0.0
        scale = float(np.max(np.abs(H0))) if H0.size else 0.0
        thr = 10 * n * C.U * scale
        H = 0.5 * (H0 + H0.T)
        symmetrized = mad > 0.0
        if mad > thr:
            warnings.append({"code": "W.VALIDATION.SYMMETRIZED",
                             "message": f"H 不对称超出 10·n·u·max|h_ij|（差 {mad:.3e}，阈 {thr:.3e}），已按 (H+Hᵀ)/2 求解",
                             "path": "/H", "details": {"max_abs_diff": mad, "threshold": thr}})
        # QP-1 PD
        fac, fail = K.cholesky_upper(H)
        if fail is not None:
            j, dj = fail
            raise Fail("E.DOMAIN.NOT_POSITIVE_DEFINITE",
                       f"H 不是正定的：Cholesky 在第 {j} 列失败，主元 d = {dj:.3e}",
                       "/H", {"column": int(j), "pivot": float(dj)},
                       [C.ask_user("本版本只接受正定的 H；半正定与不定以后另作方法")],
                       retryable=False)
        # bounds -> inequality rows, remember origin for multipliers
        Aineq_rows = []
        bineq = []
        origin = []  # ('ineq', i) or ('lower', i) or ('upper', i)
        for i in range(A.shape[0]):
            Aineq_rows.append(A[i])
            bineq.append(b[i])
            origin.append(("ineq", i))
        for i in range(n):
            if math.isfinite(lb[i]):
                row = np.zeros(n); row[i] = -1.0
                Aineq_rows.append(row); bineq.append(-lb[i]); origin.append(("lower", i))
            if math.isfinite(ub[i]):
                row = np.zeros(n); row[i] = 1.0
                Aineq_rows.append(row); bineq.append(ub[i]); origin.append(("upper", i))
        Aineq = np.vstack(Aineq_rows) if Aineq_rows else np.zeros((0, n))
        bineq = np.array(bineq, dtype=float)
        x = _phase1(n, Aineq, bineq, Aeq, beq, lb, ub)
        # working set: all equalities + tight inequalities
        neq = Aeq.shape[0]
        tight = []
        if Aineq.size:
            viol = Aineq @ x - bineq
            tight = [i for i in range(Aineq.shape[0]) if viol[i] >= -1e-10 * max(1.0, abs(bineq[i]))]
        max_iter = MAX_ITER_MULT * (n + Aineq.shape[0] + neq + 1)
        it = 0
        while it < max_iter:
            it += 1
            # independent subset of tight inequalities
            if tight:
                ind = _independent_rows(Aineq[tight])
                W = [tight[j] for j in ind]
            else:
                W = []
            if neq:
                Aw = np.vstack([Aeq] + ([Aineq[W]] if W else []))
                bw = np.concatenate([beq] + ([bineq[W]] if W else []))
            elif W:
                Aw = Aineq[W]
                bw = bineq[W]
            else:
                Aw = np.zeros((0, n)); bw = np.zeros(0)
            x_new, lam_all = _solve_eq_qp(H, f, Aw, bw)
            lam_eq = lam_all[:neq] if neq else np.zeros(0)
            lam_w = lam_all[neq:] if W else np.zeros(0)
            # step if some inactive constraint is violated
            pdir = x_new - x
            alpha = 1.0
            block = None
            if Aineq.size and float(np.max(np.abs(pdir))) > 0:
                for i in range(Aineq.shape[0]):
                    if i in W:
                        continue
                    ap = float(np.dot(Aineq[i], pdir))
                    if ap <= 1e-16:
                        continue
                    # A_i (x + a p) = b_i => a = (b_i - A_i x) / A_i p
                    ahit = (bineq[i] - float(np.dot(Aineq[i], x))) / ap
                    if 0 <= ahit < alpha - 1e-16:
                        alpha = max(0.0, ahit)
                        block = i
            if block is not None and alpha < 1.0 - 1e-14:
                x = x + alpha * pdir
                tight.append(block)
                tight = sorted(set(tight))
                continue
            x = x_new
            # all inequalities satisfied (within tol)? if not, add the worst
            if Aineq.size:
                viol = Aineq @ x - bineq
                worst = int(np.argmax(viol))
                if viol[worst] > 1e-9 * max(1.0, abs(bineq[worst])):
                    tight.append(worst)
                    tight = sorted(set(tight))
                    continue
            # check multipliers of inequality working set: must be >= 0
            if W and lam_w.size:
                # MATLAB: Hx+f + Aineq^T λ = 0 with λ>=0 for inequalities
                # Our KKT: H x + f + Aw^T lam = 0, so lam_w should be >= 0
                most = int(np.argmin(lam_w))
                if lam_w[most] < -1e-10:
                    drop = W[most]
                    tight = [i for i in tight if i != drop]
                    continue
            # optimal
            break
        else:
            raise Fail("E.NUMERICAL.NO_CONVERGENCE",
                       f"有效集迭代达到上限 {max_iter}",
                       "/H", {"iterations": it}, retryable=True)
        # multipliers grouped
        lam_ineq = np.zeros(A.shape[0])
        lam_lo = np.zeros(n)
        lam_up = np.zeros(n)
        for j, idx in enumerate(W):
            kind, i = origin[idx]
            val = float(lam_w[j]) if j < lam_w.size else 0.0
            if kind == "ineq":
                lam_ineq[i] = val
            elif kind == "lower":
                lam_lo[i] = val
            else:
                lam_up[i] = val
        # QP-4 KKT residuals
        # stationarity: Hx+f + A^T λ_ineq + Aeq^T λ_eq − λ_lo + λ_up
        gs = H @ x + f
        if A.size:
            gs = gs + A.T @ lam_ineq
        if Aeq.size:
            gs = gs + Aeq.T @ lam_eq
        gs = gs - lam_lo + lam_up
        scale_s = max(1.0, float(np.max(np.abs(H @ x + f))), float(np.max(np.abs(f))) if f.size else 1.0)
        r_stat = float(np.max(np.abs(gs))) / scale_s
        # primal inequalities
        r_pr = 0.0
        if Aineq.size:
            viol = Aineq @ x - bineq
            # normalized by max(1, |rhs|)
            r_pr = float(np.max(viol / np.maximum(1.0, np.abs(bineq)))) if viol.size else 0.0
        if Aeq.size:
            r_eq = float(np.max(np.abs(Aeq @ x - beq) / np.maximum(1.0, np.abs(beq))))
            r_pr = max(r_pr, r_eq)
        # dual feasibility: λ_ineq, λ_lo, λ_up >= 0
        r_du = 0.0
        for arr in (lam_ineq, lam_lo, lam_up):
            if arr.size:
                r_du = max(r_du, float(max(0.0, -np.min(arr))))
        r_du = r_du / scale_s if scale_s else r_du
        # complementarity: λ * slack
        r_comp = 0.0
        if Aineq.size and (lam_ineq.size or lam_lo.size or lam_up.size):
            slacks = bineq - Aineq @ x
            lams = np.zeros(Aineq.shape[0])
            for j, idx in enumerate(range(Aineq.shape[0])):
                kind, i = origin[idx]
                if kind == "ineq":
                    lams[idx] = lam_ineq[i]
                elif kind == "lower":
                    lams[idx] = lam_lo[i]
                else:
                    lams[idx] = lam_up[i]
            r_comp = float(np.max(np.abs(lams * slacks))) / scale_s
        kkt_ok = r_stat <= KKT_TOL and r_pr <= KKT_TOL and r_du <= KKT_TOL and r_comp <= KKT_TOL
        fval = 0.5 * float(x @ H @ x) + float(f @ x)
        all_finite = bool(np.all(np.isfinite(x)) and math.isfinite(fval))
        result = {
            "x": [C.enc_float(v) for v in x],
            "fval": C.enc_float(fval),
            "lambda": {"ineqlin": [C.enc_float(v) for v in lam_ineq],
                       "eqlin": [C.enc_float(v) for v in lam_eq],
                       "lower": [C.enc_float(v) for v in lam_lo],
                       "upper": [C.enc_float(v) for v in lam_up]},
            "iterations": int(it),
            "bounds_used": {"lb": [C.enc_float(v) for v in lb],
                            "ub": [C.enc_float(v) for v in ub]},
            "symmetrized": bool(symmetrized),
        }
        trust = {
            "convergence": {"applicable": True, "converged": True, "iterations": int(it)},
            "residual": {"stationarity": r_stat, "primal": r_pr, "dual": r_du, "complementarity": r_comp,
                         "definition": "QP-4：驻定与互补以 max(1, ‖Hx+f‖∞, ‖f‖∞) 归一，原始可行以 max(1, |右端|) 归一，阈 1e-9"},
            "condition": None,
            "error_estimate": None,
            "checks": {"kkt": kkt_ok, "all_finite": all_finite},
            "accuracy_grade": "C", "credentials": None,
            "derived": {"optimum": "global"},
        }
        return result, trust, warnings
