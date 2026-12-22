"""calculus.quadrature.trapz (profile 10.32 TZ-1 .. TZ-3), written from the profile.

Each trapezoid contributes h·(y_i + y_{i+1})/2. This implementation keeps every term as an
exact product (two_prod) and sums the lot with math.fsum, so the result is the correctly
rounded sum of the terms the data defines — TZ-3 asks for at most one rounding, and fsum gives
exactly that. The cumulative form carries a two-component (Neumaier) accumulator over the same exact terms,
so each partial sum is the compensated value hi + lo rather than a drifting binary64 running
total, and the whole pass stays linear in the number of points.

Independent of the reference implementation: the reference uses a Neumaier compensated kernel,
this one uses error-free transformations plus fsum. Both must land on the same correctly
rounded value for the stored data, which is what the suite compares.
"""
import math

import numpy as np

import aeoi_common as C
from aeoi_common import Fail

OP_ID = "calculus.quadrature.trapz"
VERSION = "0.5.0"
METHOD_ID = "pyscipy:trapz:twoprod+fsum"
MAX_ELEMENTS = 10 ** 7


def _manifest():
    errors = ["E.VALIDATION.SCHEMA", "E.VALIDATION.SHAPE", "E.VALIDATION.DTYPE", "E.VALIDATION.NON_FINITE",
              "E.VALIDATION.DIGEST_MISMATCH", "E.VALIDATION.REF_UNSUPPORTED", "E.VALIDATION.REF_FORBIDDEN",
              "E.VALIDATION.OPTION_CONFLICT", "E.VALIDATION.METHOD_UNAVAILABLE",
              "E.RESOURCE.INPUT_TOO_LARGE", "E.RESOURCE.TIMEOUT", "E.INTERNAL.PANIC"]
    return C.base_manifest(
        OP_ID, VERSION,
        title="Trapezoidal integration of sampled data (Python second implementation)",
        description="对采样数据做梯形积分（= MATLAB trapz；cumulative = true 时 = cumtrapz）。采样位置必须显式给出 x 或 dx，"
                    "不默认步长 1（TZ-1）。每项以无误差变换拆成精确乘积后用 fsum 求和，对给定数据是正确舍入的（TZ-3）；"
                    "与数据背后真实函数的积分之差取决于采样，算子不估计。",
        category="analysis", tags=["calculus", "quadrature", "trapz", "cumtrapz", "integration"],
        applicability={"preconditions": ["y 为 [n] 或 [k, n]（每行一个通道），n ≥ 1", "全部元素有限",
                                         "恰好给出 x 或 dx 之一", f"元素总数 ≤ {MAX_ELEMENTS}"],
                       "not_for": ["对已知函数求积分（用 calculus.quadrature.integral，它能自适应并给出误差估计）",
                                   "采样不足以描述被积函数时的定量误差（算子无法估计）"],
                       "siso_only": False},
        provenance={"algorithm": "每个区间的贡献为 h_i·(y_i + y_{i+1})/2。把 h_i 与 (y_i + y_{i+1}) 的乘积用 Dekker/Veltkamp "
                                 "无误差变换各自拆成高位与低位（x 的差与 y 的和在 f64 里都会舍入，两者都保留低位），"
                                 "交叉相乘后的全部项交给 math.fsum 一次性正确舍入求和。"
                                 "cumulative 用同一批精确项上的 Neumaier 两分量累加器，第 j 项取 hi + lo，"
                                 "不是 f64 里的朴素累加，因此部分和不随 j 漂移，整趟仍是 O(n)。",
                    "references": [
                        {"type": "textbook", "cite": "N. J. Higham, Accuracy and Stability of Numerical Algorithms, 2nd ed., SIAM 2002, ch. 4",
                         "doi": "10.1137/1.9780898718027"},
                        {"type": "paper", "cite": "R. Shewchuk, Adaptive Precision Floating-Point Arithmetic, Discrete Comput. Geom. 18, 1997",
                         "doi": "10.1007/PL00009321"}]},
        backend={"library": "python math.fsum + numpy", "routine": "op_trapz.Trapz.execute",
                 "version": C.IMPL_VERSION, "binding": "native", "license": "MIT OR Apache-2.0"},
        determinism="bitwise", tolerance_class="T1",
        sparse_support={},
        encodings={"input": ["json", "b64"], "output": ["json", "b64"]},
        limits={"max_elements": MAX_ELEMENTS},
        accuracy_grade={"target": "A", "current": "A"},
        conformance={"target": "L2", "current": "L1"},
        errors=errors, warnings=[],
        receipt={"method_id": METHOD_ID,
                 "assumptions": [
                     {"id": "spacing", "statement": "采样位置（x 或 dx）由调用方显式给出",
                      "enforced_by": "error:E.VALIDATION.OPTION_CONFLICT"},
                     {"id": "sampling", "statement": "数据采样足以描述被积函数（梯形公式对数据精确，对真实函数的误差算子无法估计）",
                      "enforced_by": "caller"},
                     {"id": "channels", "statement": "y 每行一个通道", "enforced_by": "caller"}],
                 "exactness": {"class": "approximate", "bound_kind": "none"},
                 "postconditions": ["all_finite"]},
    )


def _two_sum(a, b):
    """Exact sum a + b = s + e for two f64 values (Knuth)."""
    s = a + b
    bb = s - a
    e = (a - (s - bb)) + (b - bb)
    return s, e


def _terms(xa, xb, ya, yb):
    """The trapezoid area (xb - xa)·(ya + yb)/2 as exact f64 terms.

    Both factors are kept exactly: xb - xa and ya + yb each round in binary64, so each is split
    into a high and a low part before multiplying. Dropping the low part of the width is what a
    naive implementation gets wrong on data whose abscissae are large and close together.
    """
    hh, hl = _two_sum(xb, -xa)
    sh, sl = _two_sum(ya, yb)
    out = []
    for a in (hh, hl):
        if a == 0.0:
            continue
        for b in (sh, sl):
            if b == 0.0:
                continue
            p, e = C.two_prod(a * 0.5, b)   # a*0.5 is exact: scaling by a power of two
            out.append(p)
            out.append(e)
    return out or [0.0]


def _terms_width(h, ya, yb):
    """The trapezoid area h·(ya + yb)/2 for an exactly known width h (the dx form)."""
    sh, sl = _two_sum(ya, yb)
    out = []
    for b in (sh, sl):
        if b == 0.0:
            continue
        p, e = C.two_prod(h * 0.5, b)
        out.append(p)
        out.append(e)
    return out or [0.0]


class Trapz(C.Operator):
    OP_ID = OP_ID
    VERSION = VERSION
    MANIFEST = _manifest()

    def prepare(self, args):
        y = C.read_array(args["y"], "/y", allowed=("f64", "i64"), max_elements=MAX_ELEMENTS)
        if len(y.shape) == 1:
            rows, n = 1, y.shape[0]
            vals = y.values.astype(float).reshape(1, n)
            vector = True
        elif len(y.shape) == 2:
            rows, n = y.shape
            vals = y.values.astype(float).reshape(rows, n)
            vector = False
        else:
            raise Fail("E.VALIDATION.SHAPE", f"y 的 shape 是 {y.shape}；trapz 需要 [n] 或 [k, n]（TZ-1）", "/y/shape",
                       {"shape": y.shape}, [C.ask_user("把 y 整理成 [n] 或 [k, n]，每行一个通道")])
        if n < 1 or rows < 1:
            raise Fail("E.VALIDATION.SHAPE", "y 不能为空（TZ-1）", "/y/shape", {"shape": y.shape},
                       [C.ask_user("至少给出一个采样点")])
        has_x, has_dx = "x" in args, "dx" in args
        if has_x == has_dx:
            # TZ-1: MATLAB's default step of 1 is a common unit error, so neither is assumed.
            given = [f for f, present in (("x", has_x), ("dx", has_dx)) if present]
            raise Fail("E.VALIDATION.OPTION_CONFLICT",
                       "采样位置必须显式给出 x 或 dx 之一" + ("，不能同时给出（TZ-1）" if has_x else "（TZ-1：不默认步长 1）"),
                       "/x" if has_x else "/y",
                       {"conflicting_fields": ["/x", "/dx"], "mode": "spacing", "mode_given": given},
                       ([C.patch_remedy("drop_dx", "删掉 dx，按 x 给出的位置积分",
                                        [{"op": "remove", "path": "/dx"}])] if has_x and has_dx else []) +
                       [C.ask_user("采样位置是什么？给出 x（每点位置）或 dx（等间距步长），注意单位")],
                       agent_hint="不要猜步长 1：步长带单位，猜错会让积分值整体差一个因子")
        if has_x:
            xa = C.read_array(args["x"], "/x", allowed=("f64", "i64"), max_elements=MAX_ELEMENTS)
            if len(xa.shape) != 1 or xa.shape[0] != n:
                raise Fail("E.VALIDATION.SHAPE", f"x 的 shape 是 {xa.shape}；需要与 y 的最后一维一致 [{n}]（TZ-1）",
                           "/x/shape", {"shape": xa.shape, "expected": [n]},
                           [C.ask_user("x 的点数要与 y 的采样点数相同")])
            x = xa.values.astype(float).reshape(n)
            spacing = "x"
        else:
            dx = args["dx"]
            if isinstance(dx, bool) or not isinstance(dx, (int, float)):
                raise Fail("E.VALIDATION.DTYPE", "dx 必须是数值", "/dx", {}, [C.ask_user("给出等间距步长 dx")])
            if not math.isfinite(float(dx)):
                raise Fail("E.VALIDATION.NON_FINITE", "dx 必须有限", "/dx", {}, [C.ask_user("给出有限的步长 dx")])
            # Use dx itself as the width of every interval. Building a grid and differencing it
            # would make the widths differ from dx by a rounding, which the exact comparison sees.
            x = None
            spacing = {"dx": float(dx)}
        cumulative = bool(args.get("cumulative", False))
        return dict(y=vals, x=x, dx=None if has_x else float(args["dx"]), rows=rows, n=n,
                    vector=vector, spacing=spacing, cumulative=cumulative)

    def estimate(self, P):
        return {"n": P["n"], "channels": P["rows"], "flops_estimate": int(8 * P["rows"] * max(P["n"] - 1, 0))}

    def execute(self, P):
        y, x, dx, rows, n = P["y"], P["x"], P["dx"], P["rows"], P["n"]
        values, cumul = [], []
        for r in range(rows):
            parts = []                      # the exact terms of every trapezoid, in order
            hi = lo = 0.0                   # Neumaier accumulator for the running prefix
            partial = [0.0]
            for i in range(n - 1):
                if dx is None:
                    step = _terms(float(x[i]), float(x[i + 1]), float(y[r, i]), float(y[r, i + 1]))
                else:
                    step = _terms_width(dx, float(y[r, i]), float(y[r, i + 1]))
                parts.extend(step)
                for t in step:
                    s_ = hi + t
                    # Neumaier compensation: the part the f64 add dropped.
                    lo += (hi - s_) + t if abs(hi) >= abs(t) else (t - s_) + hi
                    hi = s_
                partial.append(hi + lo)
            total = math.fsum(parts) if parts else 0.0
            values.append(total)
            cumul.append(partial)
        if P["vector"]:
            value = C.enc_float(values[0])
            cum = C.dense_f64(np.array(cumul[0], dtype=float)) if P["cumulative"] else None
        else:
            value = C.dense_f64(np.array(values, dtype=float))
            cum = C.dense_f64(np.array(cumul, dtype=float)) if P["cumulative"] else None
        result = {"value": value, "cumulative": cum, "spacing": P["spacing"]}
        finite = all(math.isfinite(v) for v in values) and all(math.isfinite(v) for row in cumul for v in row)
        trust = {
            "convergence": {"applicable": False},
            "residual": {"applicable": False},
            "condition": {"applicable": False},
            "error_estimate": {"applicable": False,
                               "note": "梯形公式对给定数据是精确的求和（无误差变换 + fsum，一次舍入）；"
                                       "它与数据背后真实函数的积分之差取决于采样，算子无法估计（TZ-3）"},
            "checks": {"all_finite": finite},
            "accuracy_grade": "A", "credentials": None,
        }
        return result, trust, []
