"""signal.filter.filtfilt (profile 10.50 FF-1 .. FF-6), written from the profile and 10.25 FL-1 .. FL-5.

Odd extension by nfact = max(1, 3 (nfilt - 1)) samples (sos: 6 L), steady-state initial state from the FF-2
closed form times the first sample of each pass's (each section's) input, forward pass, reverse, forward pass,
reverse, cut nfact samples at both ends. The recursion is aeoi_iir.df2t (the one transposed direct-form II of
this implementation); the difference-equation postcondition (FL-4) is checked on both passes and every section.
"""
import math

import numpy as np

import aeoi_common as C
import aeoi_iir as I
from aeoi_common import Fail

OP_ID = "signal.filter.filtfilt"
VERSION = "0.5.0"
METHOD_ID = "pyscipy:filtfilt:odd-extension-steady-state"
MAX_SAMPLES = 10 ** 6


def _manifest():
    errors = ["E.VALIDATION.SCHEMA", "E.VALIDATION.SHAPE", "E.VALIDATION.DTYPE", "E.VALIDATION.NON_FINITE",
              "E.VALIDATION.DIGEST_MISMATCH", "E.VALIDATION.REF_UNSUPPORTED", "E.VALIDATION.REF_FORBIDDEN",
              "E.VALIDATION.OPTION_CONFLICT", "E.VALIDATION.ZERO_DENOMINATOR", "E.DOMAIN.NO_STEADY_STATE",
              "E.VALIDATION.METHOD_UNAVAILABLE", "E.RESOURCE.INPUT_TOO_LARGE", "E.INTERNAL.PANIC"]
    return C.base_manifest(
        OP_ID, VERSION,
        title="Zero-phase forward-backward filtering (Python second implementation)",
        description="零相位滤波（= MATLAB filtfilt）：正向滤波、反转、再滤一次、再反转，相位抵消，幅度响应为 |H|²。"
                    "两端按 MATLAB 的方式处理：奇对称延拓 nfact = 3·(nfilt − 1) 个样本（sos 为 6·节数），初始状态取稳态值乘该趟（该节）输入的首样本。"
                    "滤波器给 b/a 或 sos（同 signal.filter.filter），x 为 [n] 或 [k, n]（每行一个通道）。结果回显 pad_length 与 padding。",
        category="analysis", tags=["signal", "filter", "filtfilt", "zero-phase", "iir"],
        applicability={"preconditions": ["x 为 [n] 或 [k, n]，n > nfact", "b/a 或 sos 恰好给出一种", "Σa ≠ 0（z = 1 处有稳态）"],
                       "not_for": ["因果 / 实时滤波（用 signal.filter.filter）",
                                   "需要 scipy 缺省延拓（padlen = 3·max(len(a), len(b))）或 Gustafsson 初值的场合：两端的值不同"],
                       "siso_only": False},
        provenance={"algorithm": "b、a 补齐到同长 m 并除以 a0；nfact = max(1, 3·(m − 1))，sos 为 6·L。延拓：左端 2x₀ − x_k（k = nfact … 1），"
                                 "右端 2x_{N−1} − x_{N−1−k}（k = 1 … nfact）。初值 z：G = Σb/Σa（fsum），z_{m−2} = b_{m−1} − a_{m−1}G，"
                                 "z_i = (b_{i+1} − a_{i+1}G) + z_{i+1}；|Σa| ≤ 4·m·u·Σ|a| 报 E.DOMAIN.NO_STEADY_STATE（v0.4.35）。每趟（sos 每节）用 z·（本趟/本节输入的首样本）。"
                                 "递推：转置直接 II 型，z_i ← (b_{i+1}x − a_{i+1}y) + z_{i+1}。差分方程残差（FL-4）用无误差乘积 + 补偿求和，"
                                 "两趟、每节都查，前 m − 1 个样本不查，阈值 10·m·u（相对 Σ|a_i y| + Σ|b_i x|）。"
                                 "稳定性：分母多项式的根（与 fit.poly.roots 同一求根代码），|p| ≥ 1 时警告。",
                    "references": [
                        {"type": "textbook", "cite": "A. V. Oppenheim, R. W. Schafer, Discrete-Time Signal Processing, 3rd ed., Pearson 2010, §6.5（转置结构）"},
                        {"type": "paper", "cite": "F. Gustafsson, Determining the initial states in forward-backward filtering, IEEE Trans. Signal Processing 44(4), 1996",
                         "doi": "10.1109/78.492552"},
                        {"type": "textbook", "cite": "N. J. Higham, Accuracy and Stability of Numerical Algorithms, 2nd ed., SIAM 2002, §4.3（补偿求和）",
                         "doi": "10.1137/1.9780898718027"}]},
        backend={"library": "aeoi-pyscipy aeoi_iir (Python floats; no scipy.signal)",
                 "routine": "aeoi_iir.df2t + op_filtfilt.FiltFilt.execute", "version": C.IMPL_VERSION,
                 "binding": "native", "license": "MIT OR Apache-2.0"},
        determinism="platform_bitwise", tolerance_class="T2",
        sparse_support={},
        encodings={"input": ["json", "b64"], "output": ["json", "b64"]},
        limits={"max_samples": MAX_SAMPLES},
        accuracy_grade={"target": "B", "current": "C"},
        conformance={"target": "L2", "current": "L1"},
        errors=errors, warnings=["W.DOMAIN.UNSTABLE_SYSTEM"],
        receipt={"method_id": METHOD_ID,
                 "assumptions": [
                     {"id": "finite", "statement": "所有输入数值有限", "enforced_by": "error:E.VALIDATION.NON_FINITE"},
                     {"id": "length", "statement": "信号长于延拓长度 nfact", "enforced_by": "error:E.VALIDATION.SHAPE"},
                     {"id": "steady_state", "statement": "|Σa| > 4·m·u·Σ|a|（z = 1 不是极点，FF-2）", "enforced_by": "error:E.DOMAIN.NO_STEADY_STATE"},
                     {"id": "stable", "statement": "极点在单位圆内", "enforced_by": "warning:W.DOMAIN.UNSTABLE_SYSTEM"},
                     {"id": "edges", "statement": "两端的值取决于延拓约定（奇对称、nfact、稳态初值），这是约定而不是误差", "enforced_by": "caller"}],
                 "exactness": {"class": "approximate", "bound_kind": "none"},
                 "postconditions": ["difference_equation", "all_finite"],
                 "coverage": {"difference_equation": "full", "all_finite": "full"},
                 "guards": {"difference_equation": ["/y"], "all_finite": ["/y"]}},
    )


def _pass(sections, zis, sig, resid):
    """One forward pass through all sections; each section's state = zi * first sample of its input."""
    cur = sig
    for (b, a), zi in zip(sections, zis):
        x0 = cur[0]
        y, _ = I.df2t(b, a, cur, [z * x0 for z in zi])
        r, _ = I.diffeq_residual(b, a, cur, y, len(b) - 1)
        resid.append(r)
        cur = y
    return cur


class FiltFilt(C.Operator):
    OP_ID = OP_ID
    VERSION = VERSION
    MANIFEST = _manifest()

    def prepare(self, args):
        F = I.parse_filter(args)
        X = C.read_array(args["x"], "/x", allowed=("f64", "i64"), max_elements=MAX_SAMPLES)
        if len(X.shape) not in (1, 2) or any(d == 0 for d in X.shape):
            raise Fail("E.VALIDATION.SHAPE", f"x 的 shape 是 {X.shape}；需要 [n] 或 [k, n]（FL-2）", "/x/shape",
                       {"shape": X.shape}, [C.ask_user("核对 x 的 shape：每行一个通道")])
        sections, zis, ms = [], [], []
        for i, (b, a) in enumerate(F.sections):
            bb, aa = I.normalize(b, a)
            zi = I.steady_state_zi(bb, aa)
            if zi is None:
                raise Fail("E.DOMAIN.NO_STEADY_STATE",
                           ("a" if F.form == "ba" else f"sos 第 {i} 节的 a") + " 的系数之和为 0：z = 1 是极点（例如积分器），常数输入没有稳态，"
                           "filtfilt 的初始状态（FF-2）无定义。", F.a0_paths[i], {"section": i} if F.form == "sos" else {},
                           [C.ask_user("积分型滤波器不适合零相位滤波；核对 a，或改用 signal.filter.filter")],
                           agent_hint="积分型滤波器没有稳态；改用 signal.filter.filter 或检查分母系数", retryable=False)
            sections.append((bb, aa))
            zis.append(zi)
            ms.append(len(bb))
        if F.form == "ba":
            nfact = max(1, 3 * (ms[0] - 1))
            rule = "max(1, 3·(nfilt − 1))"
        else:
            nfact = 6 * len(sections)
            rule = "6·L（L 节，每节 nfilt = 3）"
        N = X.shape[-1]
        if N <= nfact:
            raise Fail("E.VALIDATION.SHAPE", f"信号长度 {N} 不大于延拓长度 nfact = {nfact}（FF-1）", "/x/shape",
                       {"length": N, "pad_length": nfact, "min_length": nfact + 1},
                       [C.ask_user(f"信号至少要 {nfact + 1} 个样本；或换低阶滤波器")])
        return dict(F=F, X=X, sections=sections, zis=zis, nfact=nfact, rule=rule)

    def estimate(self, P):
        X = P["X"]
        n = int(np.prod(X.shape))
        return {"samples": n, "pad_length": P["nfact"], "flops_estimate": int(4 * (n + 2 * P["nfact"]) * sum(len(b) for b, _ in P["sections"]))}

    def execute(self, P):
        X, nfact, sections, zis = P["X"], P["nfact"], P["sections"], P["zis"]
        rows = X.values.astype(float).reshape(-1, X.shape[-1]) if len(X.shape) == 2 else X.values.astype(float).reshape(1, -1)
        out = np.empty_like(rows)
        resid = []
        for r in range(rows.shape[0]):
            x = [float(v) for v in rows[r]]
            N = len(x)
            x0, xl = x[0], x[N - 1]
            left = [2.0 * x0 - x[k] for k in range(nfact, 0, -1)]
            right = [2.0 * xl - x[N - 1 - k] for k in range(1, nfact + 1)]
            ext = left + x + right
            y = _pass(sections, zis, ext, resid)
            y.reverse()
            y = _pass(sections, zis, y, resid)
            y.reverse()
            out[r] = y[nfact:nfact + N]
        res = max(resid) if resid else 0.0
        m = max(len(b) for b, _ in sections)
        thr = 10 * m * C.U
        finite = bool(np.all(np.isfinite(out)))
        # stability (FL-5): roots of each section's denominator
        unstable = 0
        for _, a in sections:
            for p in I.poles_of(a):
                if abs(p) >= 1.0:
                    unstable += 1
        warnings = []
        if unstable:
            warnings.append({"code": "W.DOMAIN.UNSTABLE_SYSTEM",
                             "message": f"滤波器有 {unstable} 个极点在单位圆上或圆外：两趟递推都可能无界增长；结果仍是差分方程的解（FF-4）",
                             "path": "/a" if P["F"].form == "ba" else "/sos", "details": {"unstable_pole_count": unstable}})
        y = out.reshape(X.shape)
        result = {"y": C.dense_f64(y), "form": P["F"].form, "pad_length": nfact, "padding": "odd"}
        trust = {
            "convergence": {"applicable": False},
            "residual": {"difference_equation": res, "threshold": thr,
                         "definition": "两趟递推（延拓后的序列上，sos 逐节）的差分方程相对残差，同 FL-4；前 m − 1 个样本（有初始状态）不查"},
            "condition": {"unstable_pole_count": unstable},
            "error_estimate": {"applicable": False,
                               "note": "每趟递推的舍入误差最多被冲激响应的 ℓ1 范数放大（FF-5）；两端的值取决于延拓约定"},
            "checks": {"difference_equation": bool(res <= thr), "all_finite": finite},
            "accuracy_grade": "C", "credentials": None,
            "derived": {"effective_response": "|H(e^{jω})|²，零相位", "nfact_rule": P["rule"]},
        }
        return result, trust, warnings
