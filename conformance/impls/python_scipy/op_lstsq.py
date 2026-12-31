"""linalg.system.lstsq (profile 10.58 LM-1 .. LM-6), written from the profile.

Uses the same Jacobi SVD kernel and rank decision as linalg.subspace.rank / linalg.matrix.pinv
(X-4c, RI-1). No numpy.linalg / LAPACK on the result path.
"""
import math

import numpy as np

import aeoi_common as C
import aeoi_kernels as K
import op_rank as RK
from aeoi_common import Fail

OP_ID = "linalg.system.lstsq"
VERSION = "0.6.0"
METHOD_ID = "pyscipy:lstsq:hestenes-jacobi-svd"
MAX_DIM = 1000  # LM-1 (same as the profile; this impl's pinv currently uses 500)


def _manifest():
    errors = ["E.VALIDATION.SCHEMA", "E.VALIDATION.SHAPE", "E.VALIDATION.DTYPE", "E.VALIDATION.NON_FINITE",
              "E.VALIDATION.DIGEST_MISMATCH", "E.VALIDATION.REF_UNSUPPORTED", "E.VALIDATION.REF_FORBIDDEN",
              "E.VALIDATION.METHOD_UNAVAILABLE", "E.NUMERICAL.NO_CONVERGENCE", "E.RESOURCE.INPUT_TOO_LARGE",
              "E.INTERNAL.PANIC"]
    return C.base_manifest(
        OP_ID, VERSION,
        title="Minimum-norm least squares (Python second implementation)",
        description="实矩阵最小范数最小二乘（= MATLAB lsqminnorm）：X = V_r Σ_r⁻¹ U_rᵀ B，秩与阈值与 rank / pinv 相同。",
        category="analysis", tags=["linalg", "lstsq", "svd", "least-squares"],
        applicability={"preconditions": ["A 为实数 [m, n]，m, n ≥ 1", "B 为 [m] 或 [m, k]", "全部元素有限",
                                         "max(m, n) ≤ 1000"],
                       "not_for": ["方的、良态的线性方程组（应用 linalg.system.solve）", "复数矩阵", "大型稀疏矩阵"],
                       "siso_only": False},
        provenance={"algorithm": RK.SVD_ALGORITHM + "。" + RK.RANK_ALGORITHM +
                    "。X = V_r·Σ_r⁻¹·U_rᵀ·B；residual_norms 是完整残差 ‖A X − B‖ 的列 2-范数。",
                    "references": RK.SVD_REFS},
        backend={"library": "aeoi-pyscipy aeoi_kernels (Python + numpy element-wise; no LAPACK)",
                 "routine": "aeoi_kernels.jacobi_svd + op_rank.rank_decision + op_lstsq.Lstsq.execute",
                 "version": C.IMPL_VERSION, "binding": "native", "license": "MIT OR Apache-2.0"},
        determinism="platform_bitwise", tolerance_class="T2",
        sparse_support={},
        encodings={"input": ["json", "b64"], "output": ["json", "b64"]},
        limits={"max_dimension": MAX_DIM, "max_jacobi_sweeps": 60},
        accuracy_grade={"target": "B", "current": "C"},
        conformance={"target": "L2", "current": "L1"},
        errors=errors, warnings=["W.NUMERICAL.RANK_AMBIGUOUS"],
        receipt={"method_id": METHOD_ID,
                 "assumptions": [
                     {"id": "finite", "statement": "A、B 的全部元素有限", "enforced_by": "error:E.VALIDATION.NON_FINITE"},
                     {"id": "threshold_is_modelling", "statement": "秩取决于 tol；缺省 tol 只区分舍入噪声",
                      "enforced_by": "caller"},
                     {"id": "separated", "statement": "阈值附近 (tol/10, 100·tol] 没有奇异值",
                      "enforced_by": "warning:W.NUMERICAL.RANK_AMBIGUOUS"}],
                 "exactness": {"class": "approximate", "bound_kind": "a_posteriori_heuristic"},
                 "postconditions": ["residual_small", "min_norm", "svd_reconstructs", "rank_well_separated"],
                 "coverage": {"residual_small": "full", "min_norm": "full", "svd_reconstructs": "full",
                              "rank_well_separated": "full"},
                 "guards": {"residual_small": ["/X", "/residual_norms"],
                            "min_norm": ["/X"],
                            "svd_reconstructs": ["/X", "/rank", "/residual_norms"],
                            "rank_well_separated": ["/X", "/rank", "/cond_r", "/residual_norms"]}},
    )


def _read_B(obj, m, max_dim=MAX_DIM):
    """LM-1: B is [m] (one rhs) or [m, k]. Returns (B as [m, k] array, vector_rhs: bool)."""
    B = C.read_array(obj, "/B", allowed=("f64", "i64"), max_elements=max_dim * max_dim)
    if len(B.shape) == 1:
        if B.shape[0] != m:
            raise Fail("E.VALIDATION.SHAPE",
                       f"B 的长度是 {B.shape[0]}，与 A 的行数 m = {m} 不一致",
                       "/B/shape", {"shape": B.shape, "m": m},
                       [C.ask_user("使 B 的行数与 A 的行数相同")])
        return B.values.astype(float).reshape(m, 1), True
    if len(B.shape) != 2:
        raise Fail("E.VALIDATION.SHAPE", f"B 的 shape 是 {B.shape}；要求 [m] 或 [m, k]",
                   "/B/shape", {"shape": B.shape}, [C.ask_user("提供长度为 m 的向量或 [m, k] 矩阵")])
    mb, k = B.shape
    if mb != m:
        raise Fail("E.VALIDATION.SHAPE",
                   f"B 的行数是 {mb}，与 A 的行数 m = {m} 不一致",
                   "/B/shape", {"shape": B.shape, "m": m},
                   [C.ask_user("使 B 的行数与 A 的行数相同")])
    if k > max_dim:
        raise Fail("E.RESOURCE.INPUT_TOO_LARGE", f"B 的列数超过上限 {max_dim}", "/B/shape",
                   {"limit": max_dim}, [C.ask_user("缩小问题规模")])
    return B.values.astype(float), False


class Lstsq(C.Operator):
    OP_ID = OP_ID
    VERSION = VERSION
    MANIFEST = _manifest()
    # The shared schema also describes options this implementation does not have. Accepting
    # them silently would break AC-1 / F-3, so they are not offered.
    MANIFEST["input_schema"]["properties"].pop("target_relative_error")

    def prepare(self, args):
        # LM-1 uses the same shape rules as rank for A, but the dimension cap is 1000
        A = RK.read_matrix(args, MAX_DIM)
        m, n = A.shape
        B, vec = _read_B(args["B"], m, MAX_DIM)
        return dict(A=A, B=B, vec=vec, tol=args.get("tol"))

    def estimate(self, P):
        m, n = P["A"].shape
        return {"rows": m, "cols": n, "rhs": P["B"].shape[1]}

    def execute(self, P):
        A, B, vec = P["A"], P["B"], P["vec"]
        m, n = A.shape
        k = B.shape[1]
        sv = RK.svd_checked(A)
        U, s, V = sv["U"], sv["s"], sv["V"]
        # U is [m, p], V is [n, p], p = min(m, n)
        dec = RK.rank_decision(s, m, n, P["tol"])
        r = dec["rank"]
        cond_r = (float(s[0] / s[r - 1]) if r > 0 else None)
        if r == 0:
            X = np.zeros((n, k))
        else:
            # X = V_r · Σ_r^{-1} · U_r^T · B
            X = (V[:, :r] * (1.0 / s[:r])) @ (U[:, :r].T @ B)
        # full residual norms (LM-2)
        resid = A @ X - B
        residual_norms = np.array([_norm2(resid[:, j]) for j in range(k)])
        # LM-4 residual_small on the truncated operator A_r = U_r Σ_r V_r^T
        if r == 0:
            Ar = np.zeros((m, n))
        else:
            Ar = (U[:, :r] * s[:r]) @ V[:, :r].T
        # η = ||Ar^T (Ar X - B)||_F / (||Ar||_F·(||Ar X - B||_F + ||Ar||_F·||X||_F) + ||B||_F)
        ArX_B = Ar @ X - B
        num = K.norm_fro(Ar.T @ ArX_B)
        nAr = K.norm_fro(Ar)
        nArX_B = K.norm_fro(ArX_B)
        nX = K.norm_fro(X)
        nB = K.norm_fro(B)
        den = nAr * (nArX_B + nAr * nX) + nB
        eta = num / den if den > 0 else num
        if eta > 1e-6:
            raise Fail("E.NUMERICAL.NO_CONVERGENCE",
                       f"截断法方程残差 η = {eta:.3e} > 1e-6，结果不可用（LM-4 / E-11b）",
                       "/A", {"eta": eta, "rank": r, "tol": dec["tol"]},
                       [C.ask_user("检查 A 的尺度或给出更合适的 tol")], retryable=False)
        residual_small = bool(eta <= 1e-8)
        # min_norm: ||V_{r+1:n}^T X||_F / ||X||_F ≤ 100·max(m,n)·u·max(1, cond_r)
        if r < n and nX > 0:
            dropped_V = V[:, r:] if V.shape[1] >= n else _null_from_V(V, n, r)
            # V from thin SVD is [n, p], p=min(m,n). If m < n, V has only p columns;
            # the remaining n-p right singular vectors (exact null of a full-rank thin factor)
            # must be included. jacobi_svd: check what V's shape is.
            drop_rel = K.norm_fro(dropped_V.T @ X) / nX
        else:
            drop_rel = 0.0
        fac = 100.0 * max(m, n) * C.U * max(1.0, cond_r if cond_r is not None else 1.0)
        min_norm = bool(drop_rel <= fac)
        X_out = X[:, 0] if vec else X
        result = {"X": C.dense_f64(X_out),
                  "residual_norms": C.dense_f64(residual_norms),
                  "rank": r, "tol": dec["tol"], "tol_source": dec["tol_source"],
                  "cond_r": cond_r}
        warnings = [RK.ambiguous_warning(dec, "X、rank、cond_r 与 residual_norms ")] if dec["ambiguous"] else []
        trust = {
            "convergence": {"applicable": True, "converged": True, "iterations": sv["sweeps"]},
            "residual": {"svd_reconstruction": sv["recon"], "svd_orthonormality": sv["orth"],
                         "threshold": sv["thr"], "definition": RK.SVD_RESIDUAL_DEF,
                         "eta": eta,
                         "eta_definition": "‖A_rᵀ(A_r·X − B)‖_F / (‖A_r‖_F·(‖A_r·X − B‖_F + ‖A_r‖_F·‖X‖_F) + ‖B‖_F)（LM-4）",
                         "min_norm_rel": drop_rel, "min_norm_threshold": fac},
            "error_estimate": {"singular_value_abs": sv["err_abs"], "basis": RK.SVD_ERROR_BASIS},
            "checks": {"residual_small": residual_small, "min_norm": min_norm,
                       "svd_reconstructs": sv["ok"], "rank_well_separated": not dec["ambiguous"]},
            "accuracy_grade": "C", "credentials": None,
        }
        return result, trust, warnings


def _norm2(x):
    x = np.asarray(x, dtype=float).ravel()
    return math.sqrt(float(np.dot(x, x)))


def _null_from_V(V, n, r):
    """Right singular vectors that were dropped, including those not in the thin factor when m < n."""
    p = V.shape[1]
    if p >= n:
        return V[:, r:]
    # complete V to an orthonormal basis of R^n
    # first use the unused columns of the thin V plus an orth complement
    kept_and_thin = V  # [n, p]
    extra = K.orth_complement(V, n, n - p)
    full = np.concatenate([V, extra], axis=1)
    return full[:, r:]
