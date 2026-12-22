"""signal.filter.conv (profile 10.68 CO-1 .. CO-6), written from the profile.

Direct summation, no FFT (CO-1). Each output element is one dot product accumulated with Dot2
(Ogita-Rump-Oishi 2005) in ascending j, which CO-4 prescribes so that two implementations agree
bit for bit; CO-6 has the runner recompute it the same way. Dot2 keeps the result close to
correctly rounded even under cancellation, where a plain running sum loses the answer entirely.

`same` follows MATLAB: length n starting at full index floor(m/2), which differs from numpy's.
"""
import math

import numpy as np

import aeoi_common as C
from aeoi_common import Fail

OP_ID = "signal.filter.conv"
VERSION = "0.5.0"
METHOD_ID = "pyscipy:conv:direct-dot2"
MAX_WORK = 10 ** 8


def _manifest():
    errors = ["E.VALIDATION.SCHEMA", "E.VALIDATION.SHAPE", "E.VALIDATION.DTYPE", "E.VALIDATION.NON_FINITE",
              "E.VALIDATION.DIGEST_MISMATCH", "E.VALIDATION.REF_UNSUPPORTED", "E.VALIDATION.REF_FORBIDDEN",
              "E.VALIDATION.METHOD_UNAVAILABLE", "E.RESOURCE.INPUT_TOO_LARGE", "E.RESOURCE.TIMEOUT",
              "E.INTERNAL.PANIC"]
    return C.base_manifest(
        OP_ID, VERSION,
        title="Convolution of two sequences (Python second implementation)",
        description="两个实序列的卷积（= MATLAB conv，也是多项式乘法）。直接求和，不用 FFT；每个元素按 j 递增用 Dot2 累加，"
                    "相消时仍接近正确舍入（CO-4）。shape 为 full（缺省）/ same / valid，same 用 MATLAB 的定义"
                    "（起点 ⌊m/2⌋），与 numpy 不同（CO-3）。",
        category="transform", tags=["signal", "conv", "convolution", "polynomial", "fir"],
        applicability={"preconditions": ["u、v 为非空一维有限实向量 [n]、[m]", f"n·m ≤ {MAX_WORK}"],
                       "not_for": ["长序列的快速卷积（本算子不提供 FFT 卷积，请分段重叠相加）", "复数序列"],
                       "siso_only": False},
        provenance={"algorithm": "c[k] = Σ_j u[j]·v[k−j]，j 从 max(0, k−m+1) 到 min(k, n−1)（CO-2）。每个元素是一次点积，"
                                 "按 j 递增用 Dot2（Ogita–Rump–Oishi 2005 算法 5.3）累加：TwoProduct 用 Veltkamp 拆分、"
                                 "不用 FMA，TwoSum 累加高位与误差，最后返回 fl(p + s)。误差界取 ORO 定理 4.3 的 "
                                 "u·|c| + γ_k²·Σ|u_j v_{k−j}|。",
                    "references": [
                        {"type": "paper", "cite": "T. Ogita, S. M. Rump, S. Oishi, Accurate sum and dot product, SIAM J. Sci. Comput. 26(6), 2005",
                         "doi": "10.1137/030601818"},
                        {"type": "textbook", "cite": "N. J. Higham, Accuracy and Stability of Numerical Algorithms, 2nd ed., SIAM 2002, §3.1",
                         "doi": "10.1137/1.9780898718027"}]},
        backend={"library": "python + numpy (no FFT)", "routine": "op_conv.Conv.execute",
                 "version": C.IMPL_VERSION, "binding": "native", "license": "MIT OR Apache-2.0"},
        determinism="bitwise", tolerance_class="T1",
        sparse_support={},
        encodings={"input": ["json", "b64"], "output": ["json", "b64"]},
        limits={"max_work": MAX_WORK},
        accuracy_grade={"target": "A", "current": "A"},
        conformance={"target": "L2", "current": "L1"},
        errors=errors, warnings=[],
        receipt={"method_id": METHOD_ID,
                 "assumptions": [
                     {"id": "finite", "statement": "所有输入有限", "enforced_by": "error:E.VALIDATION.NON_FINITE"},
                     {"id": "real", "statement": "输入为实数", "enforced_by": "error:E.VALIDATION.DTYPE"},
                     {"id": "size", "statement": f"n·m ≤ {MAX_WORK}", "enforced_by": "error:E.RESOURCE.INPUT_TOO_LARGE"}],
                 "exactness": {"class": "approximate", "bound_kind": "rigorous"},
                 "postconditions": ["all_finite"],
                 "coverage": {"all_finite": "full"},
                 "guards": {"all_finite": ["/c"]}},
    )


_SPLIT = 134217729.0  # 2^27 + 1


def _two_prod(a, b):
    """Veltkamp/Dekker exact product, no FMA (CO-4 fixes this form)."""
    p = a * b
    ca = _SPLIT * a
    ah = ca - (ca - a)
    al = a - ah
    cb = _SPLIT * b
    bh = cb - (cb - b)
    bl = b - bh
    e = al * bl - (((p - ah * bh) - al * bh) - ah * bl)
    return p, e


def _two_sum(a, b):
    s = a + b
    bb = s - a
    e = (a - (s - bb)) + (b - bb)
    return s, e


def _dot2(xs, ys):
    """Dot2 (ORO 2005, Algorithm 5.3): returns fl(p + s) and the sum of |x_i y_i|."""
    p, s = _two_prod(xs[0], ys[0])
    mag = abs(p)
    for i in range(1, len(xs)):
        h, r = _two_prod(xs[i], ys[i])
        mag += abs(h)
        p, q = _two_sum(p, h)
        s = s + (q + r)
    return p + s, mag


class Conv(C.Operator):
    OP_ID = OP_ID
    VERSION = VERSION
    MANIFEST = _manifest()

    def _vector(self, args, key):
        a = C.read_array(args[key], f"/{key}", allowed=("f64", "i64"), max_elements=10 ** 7)
        if len(a.shape) != 1 or a.shape[0] == 0:
            # CO-1: [1, n] and [n, 1] are rejected with a patch rather than silently flattened.
            fix = []
            if len(a.shape) == 2 and 1 in a.shape and a.values.size > 0:
                fix = [C.patch_remedy(f"flatten_{key}", f"把 {key} 的 shape 改为一维 [{a.values.size}]",
                                      [{"op": "replace", "path": f"/{key}/shape", "value": [int(a.values.size)]}],
                                      confirm=False)]
            raise Fail("E.VALIDATION.SHAPE", f"{key} 的 shape 是 {a.shape}；conv 需要非空一维向量 [n]（CO-1）",
                       f"/{key}/shape", {"shape": a.shape},
                       fix + [C.ask_user(f"把 {key} 整理成一维非空向量")])
        return a.values.astype(float).reshape(-1)

    def prepare(self, args):
        u = self._vector(args, "u")
        v = self._vector(args, "v")
        n, m = len(u), len(v)
        if n * m > MAX_WORK:
            raise Fail("E.RESOURCE.INPUT_TOO_LARGE", f"n·m = {n * m} 超过上限 {MAX_WORK}（CO-1）", "/u/shape",
                       {"n": n, "m": m, "limit": MAX_WORK},
                       [C.ask_user("把长序列分段后重叠相加，或缩短序列")],
                       agent_hint="本算子不提供 FFT 卷积")
        shape = args.get("shape", "full")
        if shape not in ("full", "same", "valid"):
            raise Fail("E.VALIDATION.SCHEMA", f"shape = {shape!r} 不合法", "/shape", {"shape": shape},
                       [C.ask_user('shape 可为 "full"、"same" 或 "valid"')])
        return dict(u=u, v=v, n=n, m=m, shape=shape)

    def estimate(self, P):
        return {"n": P["n"], "m": P["m"], "flops_estimate": int(20 * P["n"] * P["m"])}

    def execute(self, P):
        u, v, n, m, shape = P["u"], P["v"], P["n"], P["m"], P["shape"]
        full_len = n + m - 1
        if shape == "full":
            offset, out_len = 0, full_len
        elif shape == "same":
            offset, out_len = m // 2, n                      # CO-3: MATLAB's same, not numpy's
        else:
            offset, out_len = m - 1, max(n - m + 1, 0)
        c = np.empty(out_len, dtype=float)
        worst = 0.0
        for idx in range(out_len):
            k = offset + idx
            lo = max(0, k - m + 1)
            hi = min(k, n - 1)
            if k < 0 or k >= full_len or lo > hi:
                c[idx] = 0.0
                continue
            xs = [float(u[j]) for j in range(lo, hi + 1)]
            ys = [float(v[k - j]) for j in range(lo, hi + 1)]
            val, mag = _dot2(xs, ys)
            c[idx] = val
            kk = len(xs)
            gamma = (kk * C.U) / (1 - kk * C.U) if kk * C.U < 1 else math.inf
            worst = max(worst, C.U * abs(val) + gamma * gamma * mag)
        finite = bool(np.all(np.isfinite(c)))
        result = {"c": C.dense_f64(c), "shape": shape, "full_length": int(full_len), "offset": int(offset)}
        trust = {
            "convergence": {"applicable": False},
            "residual": {"applicable": False},
            "condition": {"applicable": False},
            "error_estimate": {"max_abs_error_bound": C.enc_float(worst),
                               "basis": "ORO 2005 定理 4.3：|ĉ − c| ≤ u·|c| + γ_k²·Σ|u_j v_{k−j}|（CO-4）"},
            "checks": {"all_finite": finite},
            "accuracy_grade": "A", "credentials": None,
        }
        return result, trust, []
