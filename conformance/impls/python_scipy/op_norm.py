"""linalg.matrix.norm (profile 10.40 NM-1 .. NM-4), written from the profile.

Vector or matrix is decided by the shape alone (NM-1), as MATLAB does. The 1 and inf norms use
compensated summation, the 2 and Frobenius norms a scaled sum of squares so that a vector of
1e200 does not overflow on the way to its norm, and the matrix 2-norm the one-sided Jacobi SVD
already in this implementation (aeoi_kernels.jacobi_svd) rather than a second SVD of its own.
"""
import math

import numpy as np

import aeoi_common as C
import aeoi_kernels as K
from aeoi_common import Fail

OP_ID = "linalg.matrix.norm"
VERSION = "0.5.0"
METHOD_ID = "pyscipy:norm:compensated-or-jacobi-svd"
MAX_ELEMENTS = 10 ** 7


def _manifest():
    errors = ["E.VALIDATION.SCHEMA", "E.VALIDATION.SHAPE", "E.VALIDATION.DTYPE", "E.VALIDATION.NON_FINITE",
              "E.VALIDATION.DIGEST_MISMATCH", "E.VALIDATION.REF_UNSUPPORTED", "E.VALIDATION.REF_FORBIDDEN",
              "E.VALIDATION.RANGE", "E.VALIDATION.METHOD_UNAVAILABLE", "E.NUMERICAL.NO_CONVERGENCE",
              "E.NUMERICAL.NON_FINITE_EVALUATION", "E.RESOURCE.INPUT_TOO_LARGE", "E.RESOURCE.TIMEOUT",
              "E.INTERNAL.PANIC"]
    return C.base_manifest(
        OP_ID, VERSION,
        title="Vector and matrix norms (Python second implementation)",
        description="向量与矩阵范数（= MATLAB norm）。形状决定按向量还是矩阵处理（NM-1），结果回显 treated_as。"
                    "向量支持任意 p ≥ 1、inf、-inf、fro；矩阵支持 1、2、inf、fro，其他 p 报 E.VALIDATION.RANGE。",
        category="analysis", tags=["linalg", "norm", "vector", "matrix", "frobenius"],
        applicability={"preconditions": ["x 为 [n]、[1, n]、[n, 1]（向量）或 [m, n]（矩阵）", "全部元素有限",
                                         f"元素总数 ≤ {MAX_ELEMENTS}"],
                       "not_for": ["条件数（用 linalg.matrix.cond）", "一般 p 的矩阵范数（NP 难）"],
                       "siso_only": False},
        provenance={"algorithm": "向量：p = 1 用 Neumaier 补偿求和；p = 2 与 fro 用缩放平方和（先除以 max|x_i|，"
                                 "避免中途上溢或下溢）；一般 p 同样先缩放再求和，幂与开方用标准库。inf 取 max|x_i|，"
                                 "-inf 取 min|x_i|。矩阵：p = 1 取最大列和、inf 取最大行和（均用补偿求和），"
                                 "fro 用缩放平方和，p = 2 取单边 Jacobi SVD 的最大奇异值，并用重构与正交性检查作为后置条件。",
                    "references": [
                        {"type": "textbook", "cite": "N. J. Higham, Accuracy and Stability of Numerical Algorithms, 2nd ed., SIAM 2002, §2, §6",
                         "doi": "10.1137/1.9780898718027"},
                        {"type": "paper", "cite": "J. Demmel, K. Veselic, Jacobi's method is more accurate than QR, SIAM J. Matrix Anal. Appl. 13(4), 1992",
                         "doi": "10.1137/0613074"}]},
        backend={"library": "aeoi-pyscipy jacobi_svd + numpy", "routine": "op_norm.Norm.execute",
                 "version": C.IMPL_VERSION, "binding": "native", "license": "MIT OR Apache-2.0"},
        determinism="platform_bitwise", tolerance_class="T1",
        sparse_support={},
        encodings={"input": ["json", "b64"], "output": ["json", "b64"]},
        limits={"max_elements": MAX_ELEMENTS, "jacobi_sweeps": 60},
        accuracy_grade={"target": "A", "current": "B"},
        conformance={"target": "L2", "current": "L1"},
        errors=errors, warnings=[],
        receipt={"method_id": METHOD_ID,
                 "assumptions": [
                     {"id": "finite", "statement": "所有输入数值有限", "enforced_by": "error:E.VALIDATION.NON_FINITE"},
                     {"id": "representable", "statement": "范数不超出 f64 范围",
                      "enforced_by": "error:E.NUMERICAL.NON_FINITE_EVALUATION"}],
                 "exactness": {"class": "approximate", "bound_kind": "a_posteriori_heuristic"},
                 "postconditions": ["decomposition_checked", "all_finite"],
                 "coverage": {"decomposition_checked": "full", "all_finite": "full"},
                 "guards": {"decomposition_checked": ["/norm"]}},
    )


def _neumaier(values):
    """Compensated sum of an iterable of f64."""
    s = c = 0.0
    for v in values:
        v = float(v)
        t = s + v
        # Neumaier: the part lost is (s - t) + v when |s| >= |v|, and (v - t) + s otherwise.
        c += (s - t) + v if abs(s) >= abs(v) else (v - t) + s
        s = t
    return s + c


def _scaled_two_norm(values):
    """sqrt(sum x_i^2) without intermediate overflow or underflow (dnrm2's scaling)."""
    m = 0.0
    for v in values:
        a = abs(float(v))
        if a > m:
            m = a
    if m == 0.0 or not math.isfinite(m):
        return m if m == 0.0 else math.inf
    acc = _neumaier((float(v) / m) ** 2 for v in values)
    return m * math.sqrt(acc)


def _general_p(values, p):
    m = max((abs(float(v)) for v in values), default=0.0)
    if m == 0.0:
        return 0.0
    acc = _neumaier(abs(float(v) / m) ** p for v in values)
    return m * acc ** (1.0 / p)


class Norm(C.Operator):
    OP_ID = OP_ID
    VERSION = VERSION
    MANIFEST = _manifest()

    def prepare(self, args):
        x = C.read_array(args["x"], "/x", allowed=("f64", "i64"), max_elements=MAX_ELEMENTS)
        shape = list(x.shape)
        if len(shape) == 1:
            vector, data = True, x.values.astype(float).reshape(-1)
        elif len(shape) == 2 and (shape[0] == 1 or shape[1] == 1):
            vector, data = True, x.values.astype(float).reshape(-1)    # NM-1: [1, n] and [n, 1] are vectors
        elif len(shape) == 2:
            vector, data = False, x.values.astype(float).reshape(shape[0], shape[1])
        else:
            raise Fail("E.VALIDATION.SHAPE", f"x 的 shape 是 {shape}；norm 需要 [n] 或 [m, n]（NM-1）", "/x/shape",
                       {"shape": shape}, [C.ask_user("把 x 整理成向量 [n] 或矩阵 [m, n]")])
        if data.size == 0:
            raise Fail("E.VALIDATION.SHAPE", "x 不能为空", "/x/shape", {"shape": shape},
                       [C.ask_user("至少给出一个元素")])
        p = args.get("p", 2)
        if isinstance(p, str):
            if p not in ("inf", "-inf", "fro"):
                raise Fail("E.VALIDATION.SCHEMA", f"p = {p!r} 不是合法的范数类型", "/p", {"p": p},
                           [C.ask_user('p 可为数值、"inf"、"-inf" 或 "fro"')])
        elif isinstance(p, bool) or not isinstance(p, (int, float)):
            raise Fail("E.VALIDATION.DTYPE", "p 必须是数值或字符串", "/p", {}, [C.ask_user("给出 p")])
        elif p < 1:
            raise Fail("E.VALIDATION.RANGE", f"p = {p} < 1 不是范数", "/p", {"p": p},
                       [C.patch_remedy("p2", "改用 p = 2", [{"op": "replace", "path": "/p", "value": 2}])])
        if not vector and not (p in ("inf", "fro") or (isinstance(p, (int, float)) and float(p) in (1.0, 2.0))):
            # NM-2: a general p matrix norm is NP-hard, so the operator refuses rather than guessing.
            raise Fail("E.VALIDATION.RANGE", f"矩阵范数只支持 p = 1、2、\"inf\"、\"fro\"；给的是 {p!r}（NM-2）", "/p",
                       {"p": p, "supported": [1, 2, "inf", "fro"]},
                       [C.patch_remedy("p2", "改用 p = 2（最大奇异值）——范数的定义变了，需用户确认",
                                       [{"op": "replace", "path": "/p", "value": 2}], confirm=True)],
                       agent_hint="一般 p 的矩阵范数是 NP 难问题，没有可用的算法")
        return dict(data=data, vector=vector, p=p, shape=shape)

    def estimate(self, P):
        n = int(np.asarray(P["data"]).size)
        return {"elements": n, "flops_estimate": n * (40 if (not P["vector"] and P["p"] == 2) else 4)}

    def execute(self, P):
        data, p, vector = P["data"], P["p"], P["vector"]
        flat = data.reshape(-1)
        decomposition_checked = True
        extra = {}
        if vector:
            if p == "inf":
                value = float(np.max(np.abs(flat)))
                bound = 0.0
            elif p == "-inf":
                value = float(np.min(np.abs(flat)))
                bound = 0.0
            elif p == "fro" or float(p) == 2.0:
                value = _scaled_two_norm(flat)
                bound = (flat.size + 2) * C.U
            elif float(p) == 1.0:
                value = _neumaier(abs(float(v)) for v in flat)
                bound = 3 * C.U
            else:
                value = _general_p(flat, float(p))
                bound = (flat.size + 6) * C.U
        else:
            if not isinstance(p, str) and float(p) == 1.0:
                value = max(_neumaier(abs(float(v)) for v in data[:, j]) for j in range(data.shape[1]))
                bound = 3 * C.U
            elif p == "inf":
                value = max(_neumaier(abs(float(v)) for v in data[i, :]) for i in range(data.shape[0]))
                bound = 3 * C.U
            elif p == "fro":
                value = _scaled_two_norm(flat)
                bound = (flat.size + 2) * C.U
            else:   # p == 2: largest singular value
                U_, sv, V_, _sweeps = K.jacobi_svd(data)
                value = float(sv[0]) if len(sv) else 0.0
                recon = U_ @ np.diag(sv) @ V_.T
                scale = max(float(np.max(np.abs(data))), 1.0)
                m = min(data.shape)
                orth = float(np.max(np.abs(U_.T @ U_ - np.eye(U_.shape[1]))))
                rec = float(np.max(np.abs(recon - data))) / scale
                decomposition_checked = rec <= 64 * flat.size * C.U and orth <= 64 * m * C.U
                bound = 8 * C.U
                extra = {"reconstruction": rec, "orthogonality": orth}
        if not math.isfinite(value):
            raise Fail("E.NUMERICAL.NON_FINITE_EVALUATION", f"范数超出 f64 范围：{C.enc_float(value)}（NM-3）", "/x",
                       {"norm": C.enc_float(value)},
                       [C.ask_user("先把数据缩放到可表示的范围，再求范数")])
        result = {"norm": value, "p": p, "treated_as": "vector" if vector else "matrix",
                  "relative_error_bound": bound}
        trust = {
            "convergence": {"applicable": False},
            "residual": {"applicable": False},
            "condition": {"applicable": False},
            "error_estimate": {"relative": bound,
                               "basis": "舍入界：补偿求和约 3u，缩放平方和约 (N+2)u，一般 p 约 (N+6)u，矩阵 2-范数用 Weyl 界（NM-3）",
                               **extra},
            "checks": {"decomposition_checked": decomposition_checked, "all_finite": math.isfinite(value)},
            "accuracy_grade": "B", "credentials": None,
        }
        return result, trust, []
